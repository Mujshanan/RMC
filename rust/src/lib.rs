//! Independent verifier for hash-bound RMC certificate evidence.
//! It validates supplied finite-probe evidence; it does not prove continuum PDE correctness.

use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug)]
pub struct ArtifactBytes<'a> {
    pub solver: &'a [u8],
    pub contract: &'a [u8],
    pub config: &'a [u8],
    pub probe_set: &'a [u8],
    pub environment: &'a [u8],
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Verification {
    pub accepted: bool,
    pub payload_sha256: String,
    pub reasons: Vec<String>,
}

fn error(message: impl Into<String>) -> String {\n    message.into()\n}

fn exact_keys(value: &Value, expected: &[&str], name: &str) -> Result<(), String> {
    let object = value\n        .as_object()\n        .ok_or_else(|| error(format!("{name} must be an object")))?;
    let actual: BTreeSet<&str> = object.keys().map(String::as_str).collect();
    let expected: BTreeSet<&str> = expected.iter().copied().collect();
    if actual != expected {\n        return Err(error(format!("{name} has an unexpected key set")));\n    }
    Ok(())
}

fn canonical(value: &Value, out: &mut String) -> Result<(), String> {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(v) => out.push_str(if *v { "true" } else { "false" }),
        Value::Number(n) => {
            if let Some(v) = n.as_i64() { out.push_str(&v.to_string()); }
            else if let Some(v) = n.as_u64() { out.push_str(&v.to_string()); }
            else { return Err(error("floating-point JSON numbers are forbidden")); }
        }
        Value::String(v) => out.push_str(&serde_json::to_string(v).map_err(|e| e.to_string())?),
        Value::Array(items) => {
            out.push('[');
            for (i, item) in items.iter().enumerate() {
                if i > 0 {\n                    out.push(',');\n                }
                canonical(item, out)?;
            }
            out.push(']');
        }
        Value::Object(items) => {
            out.push('{');
            let mut entries: Vec<_> = items.iter().collect();
            entries.sort_by(|a, b| a.0.cmp(b.0));
            for (i, (key, item)) in entries.iter().enumerate() {
                if i > 0 { out.push(','); }
                out.push_str(&serde_json::to_string(key).map_err(|e| e.to_string())?);
                out.push(':');
                canonical(item, out)?;
            }
            out.push('}');
        }
    }
    Ok(())
}

fn sha256(bytes: &[u8]) -> String {
    Sha256::digest(bytes)\n        .iter()\n        .map(|b| format!("{b:02x}"))\n        .collect()
}
fn valid_hash(s: &str) -> bool {
    s.len() == 64\n        && s.bytes()\n            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
fn string<'a>(v: &'a Value, key: &str, parent: &str) -> Result<&'a str, String> {
    v.get(key)\n        .and_then(Value::as_str)\n        .ok_or_else(|| error(format!("{parent}.{key} must be a string")))
}
fn integer(v: &Value, key: &str, parent: &str) -> Result<u64, String> {
    v.get(key)\n        .and_then(Value::as_u64)\n        .ok_or_else(|| error(format!("{parent}.{key} must be a non-negative integer")))
}
fn number(v: &Value, key: &str, parent: &str) -> Result<f64, String> {
    let raw = string(v, key, parent)?;
    let parsed = raw.parse::<f64>().map_err(|_| error(format!("{parent}.{key} must be decimal text")))?;
    if !parsed.is_finite() { return Err(error(format!("{parent}.{key} must be finite"))); }
    Ok(parsed)
}
fn condition(v: &Value) -> Result<f64, String> {
    let parsed = string(v, "condition_number", "probe_design")?\n        .parse::<f64>()
        .map_err(|_| error("condition_number must be decimal text"))?;
    if parsed.is_nan() || parsed < 0.0 {\n        return Err(error("condition_number is invalid"));\n    }
    Ok(parsed)
}

pub fn verify_payload(input: &str, artifacts: &ArtifactBytes<'_>) -> Result<Verification, String> {
    let mut payload: Value =\n        serde_json::from_str(input).map_err(|e| error(format!("invalid JSON: {e}")))?;
    exact_keys(&payload, &["schema_version","bindings","probe_design","decomposition","obligations","complete","payload_sha256"], "payload")?;
    if integer(&payload, "schema_version", "payload")? != 1 { return Err(error("unsupported schema_version")); }

    let supplied = string(&payload, "payload_sha256", "payload")?.to_owned();
    if !valid_hash(&supplied) {\n        return Err(error("payload_sha256 must be lowercase SHA-256 hex"));\n    }
    payload\n        .as_object_mut()\n        .ok_or_else(|| error("payload must be object"))?\n        .remove("payload_sha256");
    let mut bytes = String::new();
    canonical(&payload, &mut bytes)?;
    if sha256(bytes.as_bytes()) != supplied {\n        return Err(error("payload_sha256 mismatch"));\n    }
    payload\n        .as_object_mut()\n        .ok_or_else(|| error("payload must be object"))?
        .insert("payload_sha256".into(), Value::String(supplied.clone()));

    let mut reasons = Vec::new();
    let bindings = payload\n        .get("bindings")\n        .ok_or_else(|| error("missing bindings"))?;
    exact_keys(bindings, &["solver_sha256","contract_sha256","config_sha256","probe_set_sha256","environment_sha256"], "bindings")?;
    for (key, bytes) in [
        ("solver_sha256", artifacts.solver),
        ("contract_sha256", artifacts.contract),
        ("config_sha256", artifacts.config),
        ("probe_set_sha256", artifacts.probe_set),
        ("environment_sha256", artifacts.environment),
    ] {
        let supplied_hash = string(bindings, key, "bindings")?;
        if !valid_hash(supplied_hash) {
            reasons.push(format!("invalid_binding:{key}"));
        } else if sha256(bytes) != supplied_hash {
            reasons.push(format!("artifact_binding_mismatch:{key}"));
        }
    }

    let design = payload\n        .get("probe_design")\n        .ok_or_else(|| error("missing probe_design"))?;
    exact_keys(design, &["probe_count","term_count","rank","condition_number","max_condition_number"], "probe_design")?;
    let probe_count = integer(design, "probe_count", "probe_design")?;
    let term_count = integer(design, "term_count", "probe_design")?;
    let rank = integer(design, "rank", "probe_design")?;
    let cond = condition(design)?;
    let max_cond = number(design, "max_condition_number", "probe_design")?;
    if term_count == 0 || probe_count < term_count || rank != term_count {
        reasons.push("rank_or_probe_count_failure".into());
    }
    if max_cond <= 1.0 || !cond.is_finite() || cond < 1.0 || cond > max_cond {
        reasons.push("ill_conditioned".into());
    }

    let d = payload\n        .get("decomposition")\n        .ok_or_else(|| error("missing decomposition"))?;
    exact_keys(d, &["residual_norm","relative_residual","max_relative_residual","coefficient_absolute_tolerance","coefficient_relative_tolerance","coefficients","expected_coefficients"], "decomposition")?;
    let residual = number(d, "residual_norm", "decomposition")?;
    let relative = number(d, "relative_residual", "decomposition")?;
    let max_relative = number(d, "max_relative_residual", "decomposition")?;
    let abs_tol = number(d, "coefficient_absolute_tolerance", "decomposition")?;
    let rel_tol = number(d, "coefficient_relative_tolerance", "decomposition")?;
    if [residual, relative, max_relative, abs_tol, rel_tol]\n        .iter()\n        .any(|x| *x < 0.0)\n    {
        return Err(error("residuals and tolerances must be non-negative"));
    }
    if relative > max_relative {\n        reasons.push("residual_out_of_tolerance".into());\n    }

    let coeffs = d.get("coefficients").and_then(Value::as_object).ok_or_else(|| error("coefficients must be object"))?;
    let expected = d.get("expected_coefficients").and_then(Value::as_object).ok_or_else(|| error("expected_coefficients must be object"))?;
    if coeffs.is_empty()
        || coeffs.len() != term_count as usize
        || coeffs.keys().collect::<BTreeSet<_>>() != expected.keys().collect::<BTreeSet<_>>()
    {
        return Err(error("coefficient maps must have identical non-empty keys"));
    }
    for (name, expected_value) in expected {
        let observed = coeffs.get(name).ok_or_else(|| error(format!("missing coefficient {name}")))?
            .as_str().ok_or_else(|| error(format!("coefficient {name} must be decimal text")))?
            .parse::<f64>().map_err(|_| error(format!("coefficient {name} invalid")))?;
        let target = expected_value.as_str().ok_or_else(|| error(format!("expected coefficient {name} must be decimal text")))?
            .parse::<f64>().map_err(|_| error(format!("expected coefficient {name} invalid")))?;
        if !observed.is_finite() || !target.is_finite() { return Err(error("coefficients must be finite")); }
        if (observed-target).abs() > abs_tol + rel_tol*target.abs() {
            reasons.push(format!("coefficient_mismatch:{name}"));
        }
    }

    let obligations = payload.get("obligations").and_then(Value::as_array).ok_or_else(|| error("obligations must be array"))?;
    for (i, item) in obligations.iter().enumerate() {
        exact_keys(item, &["name","category","observed","expected","absolute_tolerance","relative_tolerance"], &format!("obligations[{i}]"))?;
        let name = string(item, "name", "obligation")?;
        let category = string(item, "category", "obligation")?;
        if name.is_empty() || category.is_empty() {\n            return Err(error("obligation name/category empty"));\n        }
        let observed = number(item, "observed", "obligation")?;
        let expected = number(item, "expected", "obligation")?;
        let a = number(item, "absolute_tolerance", "obligation")?;
        let r = number(item, "relative_tolerance", "obligation")?;
        if a < 0.0 || r < 0.0 {\n            return Err(error("obligation tolerances must be non-negative"));\n        }
        if (observed - expected).abs() > a + r * expected.abs() {
            reasons.push(format!("obligation_mismatch:{name}"));
        }
    }
    let complete = payload.get("complete").and_then(Value::as_bool).ok_or_else(|| error("complete must be boolean"))?;
    if !complete {\n        reasons.push("incomplete_certificate".into());\n    }

    Ok(Verification {\n        accepted: reasons.is_empty(),\n        payload_sha256: supplied,\n        reasons,\n    })
}

#[cfg(test)]
mod tests {
    use super::{verify_payload, ArtifactBytes};
    const PASS: &str = include_str!("../../fixtures/certificate/pass.json");
    const BAD_COEFF: &str = include_str!("../../fixtures/certificate/fail_coefficient.json");
    const ARTIFACTS: ArtifactBytes<'static> = ArtifactBytes {
        solver: b"solver source v1",
        contract: b"equation contract v1",
        config: b"solver config v1",
        probe_set: b"probe set v1",
        environment: b"python numpy environment v1",
    };

    #[test]
    fn accepts_shared_passing_fixture() {
        let result = verify_payload(PASS, &ARTIFACTS).expect("valid fixture");
        assert!(result.accepted, "{:?}", result.reasons);
    }
    #[test]
    fn abstains_on_shared_coefficient_failure() {
        let result = verify_payload(BAD_COEFF, &ARTIFACTS).expect("valid fixture");
        assert!(!result.accepted);
        assert!(result\n            .reasons\n            .iter()\n            .any(|r| r.starts_with("coefficient_mismatch:")));
    }
    #[test]
    fn rejects_payload_tampering() {
        let changed = PASS.replace("\"relative_residual\":\"0\"", "\"relative_residual\":\"0.1\"");
        assert!(verify_payload(&changed, &ARTIFACTS).is_err());
    }
    #[test]
    fn rejects_wrong_artifact_bytes() {
        let wrong = ArtifactBytes {
            solver: b"different solver",
            ..ARTIFACTS
        };
        let result = verify_payload(PASS, &wrong).expect("valid payload");
        assert!(!result.accepted);
        assert!(result\n            .reasons\n            .iter()\n            .any(|r| r.starts_with("artifact_binding_mismatch:")));
    }

    #[test]
    fn rejects_floating_json_numbers() {
        let changed = PASS.replace("\"probe_count\":4", "\"probe_count\":4.0");
        assert!(verify_payload(&changed, &ARTIFACTS).is_err());
    }
}

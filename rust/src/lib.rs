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

fn error(message: impl Into<String>) -> String {
    message.into()
}

fn exact_keys(value: &Value, expected: &[&str], name: &str) -> Result<(), String> {
    let object = value
        .as_object()
        .ok_or_else(|| error(format!("{name} must be an object")))?;
    let actual: BTreeSet<&str> = object.keys().map(String::as_str).collect();
    let expected: BTreeSet<&str> = expected.iter().copied().collect();
    if actual != expected {
        return Err(error(format!("{name} has an unexpected key set")));
    }
    Ok(())
}

fn canonical(value: &Value, out: &mut String) -> Result<(), String> {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(value) => out.push_str(if *value { "true" } else { "false" }),
        Value::Number(number) => {
            if let Some(value) = number.as_i64() {
                out.push_str(&value.to_string());
            } else if let Some(value) = number.as_u64() {
                out.push_str(&value.to_string());
            } else {
                return Err(error("floating-point JSON numbers are forbidden"));
            }
        }
        Value::String(value) => {
            out.push_str(&serde_json::to_string(value).map_err(|e| e.to_string())?);
        }
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                canonical(item, out)?;
            }
            out.push(']');
        }
        Value::Object(items) => {
            out.push('{');
            let mut entries: Vec<_> = items.iter().collect();
            entries.sort_by(|left, right| left.0.cmp(right.0));
            for (index, (key, item)) in entries.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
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
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

fn valid_hash(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

fn string<'a>(value: &'a Value, key: &str, parent: &str) -> Result<&'a str, String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .ok_or_else(|| error(format!("{parent}.{key} must be a string")))
}

fn integer(value: &Value, key: &str, parent: &str) -> Result<u64, String> {
    value
        .get(key)
        .and_then(Value::as_u64)
        .ok_or_else(|| error(format!("{parent}.{key} must be a non-negative integer")))
}

fn number(value: &Value, key: &str, parent: &str) -> Result<f64, String> {
    let raw = string(value, key, parent)?;
    let parsed = raw
        .parse::<f64>()
        .map_err(|_| error(format!("{parent}.{key} must be decimal text")))?;
    if !parsed.is_finite() {
        return Err(error(format!("{parent}.{key} must be finite")));
    }
    Ok(parsed)
}

fn condition_number(value: &Value) -> Result<f64, String> {
    let parsed = string(value, "condition_number", "probe_design")?
        .parse::<f64>()
        .map_err(|_| error("condition_number must be decimal text"))?;
    if parsed.is_nan() || parsed < 0.0 {
        return Err(error("condition_number is invalid"));
    }
    Ok(parsed)
}

pub fn verify_payload(input: &str, artifacts: &ArtifactBytes<'_>) -> Result<Verification, String> {
    let mut payload: Value =
        serde_json::from_str(input).map_err(|e| error(format!("invalid JSON: {e}")))?;
    exact_keys(
        &payload,
        &[
            "schema_version",
            "bindings",
            "probe_design",
            "decomposition",
            "obligations",
            "complete",
            "payload_sha256",
        ],
        "payload",
    )?;
    if integer(&payload, "schema_version", "payload")? != 1 {
        return Err(error("unsupported schema_version"));
    }

    let supplied_digest = string(&payload, "payload_sha256", "payload")?.to_owned();
    if !valid_hash(&supplied_digest) {
        return Err(error("payload_sha256 must be lowercase SHA-256 hex"));
    }
    payload
        .as_object_mut()
        .ok_or_else(|| error("payload must be object"))?
        .remove("payload_sha256");
    let mut canonical_bytes = String::new();
    canonical(&payload, &mut canonical_bytes)?;
    if sha256(canonical_bytes.as_bytes()) != supplied_digest {
        return Err(error("payload_sha256 mismatch"));
    }
    payload
        .as_object_mut()
        .ok_or_else(|| error("payload must be object"))?
        .insert(
            "payload_sha256".to_owned(),
            Value::String(supplied_digest.clone()),
        );

    let mut reasons = Vec::new();
    let bindings = payload
        .get("bindings")
        .ok_or_else(|| error("missing bindings"))?;
    exact_keys(
        bindings,
        &[
            "solver_sha256",
            "contract_sha256",
            "config_sha256",
            "probe_set_sha256",
            "environment_sha256",
        ],
        "bindings",
    )?;
    for (key, artifact) in [
        ("solver_sha256", artifacts.solver),
        ("contract_sha256", artifacts.contract),
        ("config_sha256", artifacts.config),
        ("probe_set_sha256", artifacts.probe_set),
        ("environment_sha256", artifacts.environment),
    ] {
        let expected_hash = string(bindings, key, "bindings")?;
        if !valid_hash(expected_hash) {
            reasons.push(format!("invalid_binding:{key}"));
        } else if sha256(artifact) != expected_hash {
            reasons.push(format!("artifact_binding_mismatch:{key}"));
        }
    }

    let design = payload
        .get("probe_design")
        .ok_or_else(|| error("missing probe_design"))?;
    exact_keys(
        design,
        &[
            "probe_count",
            "term_count",
            "rank",
            "condition_number",
            "max_condition_number",
        ],
        "probe_design",
    )?;
    let probe_count = integer(design, "probe_count", "probe_design")?;
    let term_count = integer(design, "term_count", "probe_design")?;
    let rank = integer(design, "rank", "probe_design")?;
    let condition = condition_number(design)?;
    let max_condition = number(design, "max_condition_number", "probe_design")?;
    if term_count == 0 || probe_count < term_count || rank != term_count {
        reasons.push("rank_or_probe_count_failure".to_owned());
    }
    if max_condition <= 1.0
        || !condition.is_finite()
        || condition < 1.0
        || condition > max_condition
    {
        reasons.push("ill_conditioned".to_owned());
    }

    let decomposition = payload
        .get("decomposition")
        .ok_or_else(|| error("missing decomposition"))?;
    exact_keys(
        decomposition,
        &[
            "residual_norm",
            "relative_residual",
            "max_relative_residual",
            "coefficient_absolute_tolerance",
            "coefficient_relative_tolerance",
            "coefficients",
            "expected_coefficients",
        ],
        "decomposition",
    )?;
    let residual = number(decomposition, "residual_norm", "decomposition")?;
    let relative = number(decomposition, "relative_residual", "decomposition")?;
    let max_relative = number(decomposition, "max_relative_residual", "decomposition")?;
    let absolute_tolerance = number(
        decomposition,
        "coefficient_absolute_tolerance",
        "decomposition",
    )?;
    let relative_tolerance = number(
        decomposition,
        "coefficient_relative_tolerance",
        "decomposition",
    )?;
    if [
        residual,
        relative,
        max_relative,
        absolute_tolerance,
        relative_tolerance,
    ]
    .iter()
    .any(|value| *value < 0.0)
    {
        return Err(error("residuals and tolerances must be non-negative"));
    }
    if relative > max_relative {
        reasons.push("residual_out_of_tolerance".to_owned());
    }

    let coefficients = decomposition
        .get("coefficients")
        .and_then(Value::as_object)
        .ok_or_else(|| error("coefficients must be object"))?;
    let expected_coefficients = decomposition
        .get("expected_coefficients")
        .and_then(Value::as_object)
        .ok_or_else(|| error("expected_coefficients must be object"))?;
    if coefficients.is_empty()
        || coefficients.len() != term_count as usize
        || coefficients.keys().collect::<BTreeSet<_>>()
            != expected_coefficients.keys().collect::<BTreeSet<_>>()
    {
        return Err(error(
            "coefficient maps must match each other and term_count",
        ));
    }
    for (name, expected_value) in expected_coefficients {
        let observed = coefficients
            .get(name)
            .ok_or_else(|| error(format!("missing coefficient {name}")))?
            .as_str()
            .ok_or_else(|| error(format!("coefficient {name} must be decimal text")))?
            .parse::<f64>()
            .map_err(|_| error(format!("coefficient {name} invalid")))?;
        let expected = expected_value
            .as_str()
            .ok_or_else(|| error(format!("expected coefficient {name} must be decimal text")))?
            .parse::<f64>()
            .map_err(|_| error(format!("expected coefficient {name} invalid")))?;
        if !observed.is_finite() || !expected.is_finite() {
            return Err(error("coefficients must be finite"));
        }
        if (observed - expected).abs() > absolute_tolerance + relative_tolerance * expected.abs() {
            reasons.push(format!("coefficient_mismatch:{name}"));
        }
    }

    let obligations = payload
        .get("obligations")
        .and_then(Value::as_array)
        .ok_or_else(|| error("obligations must be array"))?;
    for (index, obligation) in obligations.iter().enumerate() {
        exact_keys(
            obligation,
            &[
                "name",
                "category",
                "observed",
                "expected",
                "absolute_tolerance",
                "relative_tolerance",
            ],
            &format!("obligations[{index}]"),
        )?;
        let name = string(obligation, "name", "obligation")?;
        let category = string(obligation, "category", "obligation")?;
        if name.is_empty() || category.is_empty() {
            return Err(error("obligation name/category empty"));
        }
        let observed = number(obligation, "observed", "obligation")?;
        let expected = number(obligation, "expected", "obligation")?;
        let absolute = number(obligation, "absolute_tolerance", "obligation")?;
        let relative = number(obligation, "relative_tolerance", "obligation")?;
        if absolute < 0.0 || relative < 0.0 {
            return Err(error("obligation tolerances must be non-negative"));
        }
        if (observed - expected).abs() > absolute + relative * expected.abs() {
            reasons.push(format!("obligation_mismatch:{name}"));
        }
    }

    let complete = payload
        .get("complete")
        .and_then(Value::as_bool)
        .ok_or_else(|| error("complete must be boolean"))?;
    if !complete {
        reasons.push("incomplete_certificate".to_owned());
    }

    Ok(Verification {
        accepted: reasons.is_empty(),
        payload_sha256: supplied_digest,
        reasons,
    })
}

#[cfg(test)]
mod tests {
    use super::{verify_payload, ArtifactBytes};

    const PASS: &str = include_str!("../../fixtures/certificate/pass.json");
    const BAD_COEFFICIENT: &str = include_str!("../../fixtures/certificate/fail_coefficient.json");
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
        let result = verify_payload(BAD_COEFFICIENT, &ARTIFACTS).expect("valid fixture");
        assert!(!result.accepted);
        assert!(result
            .reasons
            .iter()
            .any(|reason| reason.starts_with("coefficient_mismatch:")));
    }

    #[test]
    fn rejects_payload_tampering() {
        let changed = PASS.replace(
            "\"relative_residual\":\"0\"",
            "\"relative_residual\":\"0.1\"",
        );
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
        assert!(result
            .reasons
            .iter()
            .any(|reason| reason.starts_with("artifact_binding_mismatch:")));
    }

    #[test]
    fn rejects_floating_json_numbers() {
        let changed = PASS.replace("\"probe_count\":4", "\"probe_count\":4.0");
        assert!(verify_payload(&changed, &ARTIFACTS).is_err());
    }
}

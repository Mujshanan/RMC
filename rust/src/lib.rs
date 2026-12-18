//! Independent verifier for hash-bound RMC certificate evidence.
//! It validates supplied finite-probe evidence; it does not prove continuum PDE correctness.

use serde::de::{self, MapAccess, SeqAccess, Visitor};
use serde::{Deserialize, Deserializer};
use serde_json::{Map, Number, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

struct StrictValue(Value);

impl<'de> Deserialize<'de> for StrictValue {
    fn deserialize<D>(deserializer: D) -> Result<Self, D::Error>
    where
        D: Deserializer<'de>,
    {
        struct StrictValueVisitor;

        impl<'de> Visitor<'de> for StrictValueVisitor {
            type Value = StrictValue;

            fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
                formatter.write_str("a JSON value without duplicate object keys")
            }

            fn visit_bool<E>(self, value: bool) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::Bool(value)))
            }

            fn visit_i64<E>(self, value: i64) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::Number(Number::from(value))))
            }

            fn visit_u64<E>(self, value: u64) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::Number(Number::from(value))))
            }

            fn visit_f64<E>(self, value: f64) -> Result<Self::Value, E>
            where
                E: de::Error,
            {
                Number::from_f64(value)
                    .map(|number| StrictValue(Value::Number(number)))
                    .ok_or_else(|| E::custom("non-finite JSON number"))
            }

            fn visit_str<E>(self, value: &str) -> Result<Self::Value, E>
            where
                E: de::Error,
            {
                Ok(StrictValue(Value::String(value.to_owned())))
            }

            fn visit_string<E>(self, value: String) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::String(value)))
            }

            fn visit_none<E>(self) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::Null))
            }

            fn visit_unit<E>(self) -> Result<Self::Value, E> {
                Ok(StrictValue(Value::Null))
            }

            fn visit_seq<A>(self, mut sequence: A) -> Result<Self::Value, A::Error>
            where
                A: SeqAccess<'de>,
            {
                let mut values = Vec::new();
                while let Some(value) = sequence.next_element::<StrictValue>()? {
                    values.push(value.0);
                }
                Ok(StrictValue(Value::Array(values)))
            }

            fn visit_map<A>(self, mut object: A) -> Result<Self::Value, A::Error>
            where
                A: MapAccess<'de>,
            {
                let mut values = Map::new();
                while let Some(key) = object.next_key::<String>()? {
                    if values.contains_key(&key) {
                        return Err(de::Error::custom(format!("duplicate JSON key: {key}")));
                    }
                    let value = object.next_value::<StrictValue>()?;
                    values.insert(key, value.0);
                }
                Ok(StrictValue(Value::Object(values)))
            }
        }

        deserializer.deserialize_any(StrictValueVisitor)
    }
}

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
    let mut deserializer = serde_json::Deserializer::from_str(input);
    let mut payload = StrictValue::deserialize(&mut deserializer)
        .map_err(|e| error(format!("invalid JSON: {e}")))?
        .0;
    deserializer
        .end()
        .map_err(|e| error(format!("invalid JSON: {e}")))?;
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

    #[test]
    fn rejects_duplicate_json_keys() {
        let duplicate = r#"{"schema_version":1,"schema_version":1}"#;
        assert!(verify_payload(duplicate, &ARTIFACTS)
            .unwrap_err()
            .contains("duplicate JSON key"));
    }
}

#[rustfmt::skip]
mod heat_equation {

use super::StrictValue;
use serde::Deserialize;
use serde_json::Value;
use sha2::{Digest,Sha256};
use std::collections::BTreeSet;

pub struct HeatArtifacts<'a>{pub solver:&'a [u8],pub contract:&'a [u8],pub config:&'a [u8],pub environment:&'a [u8]}
#[derive(Debug,PartialEq,Eq)] pub struct HeatVerification{pub accepted:bool,pub reasons:Vec<String>}
fn sha(b:&[u8])->String{Sha256::digest(b).iter().map(|x|format!("{x:02x}")).collect()}
fn canon(v:&Value,o:&mut String)->Result<(),String>{match v{
 Value::Null=>o.push_str("null"),Value::Bool(b)=>o.push_str(if *b{"true"}else{"false"}),
 Value::Number(n)=>if let Some(i)=n.as_i64(){o.push_str(&i.to_string())}else if let Some(i)=n.as_u64(){o.push_str(&i.to_string())}else{return Err("float JSON number forbidden".into())},
 Value::String(s)=>o.push_str(&serde_json::to_string(s).map_err(|e|e.to_string())?),
 Value::Array(a)=>{o.push('[');for(i,x)in a.iter().enumerate(){if i>0{o.push(',')}canon(x,o)?}o.push(']')},
 Value::Object(m)=>{o.push('{');let mut e:Vec<_>=m.iter().collect();e.sort_by(|a,b|a.0.cmp(b.0));for(i,(k,x))in e.iter().enumerate(){if i>0{o.push(',')}o.push_str(&serde_json::to_string(k).map_err(|e|e.to_string())?);o.push(':');canon(x,o)?}o.push('}')}
}Ok(())}
fn keys(v:&Value,ks:&[&str],name:&str)->Result<(),String>{let m=v.as_object().ok_or(format!("{name} not object"))?;let a:BTreeSet<_>=m.keys().map(String::as_str).collect();let e:BTreeSet<_>=ks.iter().copied().collect();if a!=e{return Err(format!("{name} key mismatch"))}Ok(())}
fn valid_decimal(s:&str)->bool{
 let b=s.as_bytes();let mut i=0;
 if i<b.len()&&b[i]==b'-'{i+=1}
 if i>=b.len(){return false}
 if b[i]==b'0'{i+=1;if i<b.len()&&b[i].is_ascii_digit(){return false}}
 else if (b'1'..=b'9').contains(&b[i]){while i<b.len()&&b[i].is_ascii_digit(){i+=1}}
 else{return false}
 if i<b.len()&&b[i]==b'.'{i+=1;let start=i;while i<b.len()&&b[i].is_ascii_digit(){i+=1}if i==start{return false}}
 if i<b.len()&&(b[i]==b'e'||b[i]==b'E'){i+=1;if i<b.len()&&(b[i]==b'+'||b[i]==b'-'){i+=1}let start=i;while i<b.len()&&b[i].is_ascii_digit(){i+=1}if i==start{return false}}
 i==b.len()
}
fn num(v:&Value,k:&str,p:&str)->Result<f64,String>{let s=v.get(k).and_then(Value::as_str).ok_or(format!("{p}.{k} not decimal string"))?;if !valid_decimal(s){return Err(format!("{p}.{k} invalid decimal string grammar"))}let x=s.parse::<f64>().map_err(|_|format!("{p}.{k} invalid"))?;if !x.is_finite(){return Err(format!("{p}.{k} nonfinite"))}Ok(x)}
fn int(v:&Value,k:&str,p:&str)->Result<usize,String>{v.get(k).and_then(Value::as_u64).and_then(|x| usize::try_from(x).ok()).ok_or(format!("{p}.{k} not representable integer"))}
pub fn verify_heat_payload(input:&str,a:&HeatArtifacts<'_>)->Result<HeatVerification,String>{
 let mut deserializer=serde_json::Deserializer::from_str(input);
 let p=StrictValue::deserialize(&mut deserializer).map_err(|e|e.to_string())?.0;
 deserializer.end().map_err(|e|e.to_string())?;
 keys(&p,&["schema_version","physics","grid","solution","bindings","complete","payload_sha256"],"payload")?;
 if int(&p,"schema_version","payload")?!=1{return Err("unsupported schema".into())}
 let digest=p["payload_sha256"].as_str().ok_or("digest missing")?;
 let mut unsigned=p.clone();unsigned.as_object_mut().unwrap().remove("payload_sha256");let mut bytes=String::new();canon(&unsigned,&mut bytes)?;
 if sha(bytes.as_bytes())!=digest{return Err("payload digest mismatch".into())}
 keys(&p["bindings"],&["solver_sha256","contract_sha256","config_sha256","environment_sha256"],"bindings")?;
 let mut reasons=Vec::new();
 for(n,b)in[("solver",a.solver),("contract",a.contract),("config",a.config),("environment",a.environment)]{let expected_hash=sha(b);if p["bindings"][format!("{n}_sha256")].as_str()!=Some(expected_hash.as_str()){reasons.push(format!("artifact_binding_mismatch:{n}"))}}
 let ph=&p["physics"];keys(ph,&["alpha","dx","dt","residual_tolerance","initial_tolerance","boundary_tolerance","grid_tolerance","max_stability_number"],"physics")?;
 let alpha=num(ph,"alpha","physics")?;let dx=num(ph,"dx","physics")?;let dt=num(ph,"dt","physics")?;
 let rt=num(ph,"residual_tolerance","physics")?;let it=num(ph,"initial_tolerance","physics")?;let bt=num(ph,"boundary_tolerance","physics")?;let gt=num(ph,"grid_tolerance","physics")?;let mr=num(ph,"max_stability_number","physics")?;
 if alpha<=0.||dx<=0.||dt<=0.||[rt,it,bt,gt,mr].iter().any(|x|*x<0.){return Err("invalid numeric contract".into())}
 if alpha!=0.1||rt!=1e-12||it!=1e-10||bt!=1e-12||gt!=1e-12||mr!=0.5{return Err("payload differs from verifier-pinned heat policy".into())}
 keys(&p["grid"],&["nx","nt"],"grid")?;let nx=int(&p["grid"],"nx","grid")?;let nt=int(&p["grid"],"nt","grid")?;if nx<2||nt<1||(nx.saturating_add(1)).saturating_mul(nt.saturating_add(1))>1_000_000{return Err("invalid or oversized grid".into())}
 let rows=p["solution"].as_array().ok_or("solution not array")?;if rows.len()!=nt+1{return Err("time shape mismatch".into())}
 let mut u=Vec::new();for row in rows{let cells=row.as_array().ok_or("row not array")?;if cells.len()!=nx+1{return Err("space shape mismatch".into())}let mut r=Vec::new();for x in cells{let s=x.as_str().ok_or("solution values must be strings")?;if !valid_decimal(s){return Err("invalid solution decimal grammar".into())}let v=s.parse::<f64>().map_err(|_|"invalid solution value")?;if !v.is_finite(){return Err("nonfinite solution".into())}r.push(v)}u.push(r)}
 if (dx-1.0/nx as f64).abs()>gt{reasons.push("grid_spacing_mismatch".into())}
 let ratio=alpha*dt/(dx*dx);if !ratio.is_finite(){return Err("nonfinite stability number".into())}if ratio>mr{reasons.push("stability_limit_exceeded".into())}
 for i in 0..=nx{let exact=(std::f64::consts::PI*i as f64/nx as f64).sin();if (u[0][i]-exact).abs()>it{reasons.push("initial_condition_mismatch".into());break}}
 for row in &u{if row[0].abs()>bt||row[nx].abs()>bt{reasons.push("boundary_condition_mismatch".into());break}}
 let mut residual:f64=0.;for n in 0..nt{for i in 1..nx{let expected=u[n][i]+ratio*(u[n][i-1]-2.*u[n][i]+u[n][i+1]);residual=residual.max((u[n+1][i]-expected).abs())}}
 if residual>rt{reasons.push("discrete_pde_residual_exceeded".into())}
 let complete=p["complete"].as_bool().ok_or("complete not bool")?;if !complete{reasons.push("incomplete_certificate".into())}
 Ok(HeatVerification{accepted:reasons.is_empty(),reasons})
}

#[cfg(test)]
mod heat_tests {
 use super::{verify_heat_payload,HeatArtifacts,StrictValue};
 use serde::Deserialize;
 const A:HeatArtifacts<'static>=HeatArtifacts{solver:b"rmc heat solver fixture v1",contract:b"u_t = alpha u_xx; x in [0,1]; zero Dirichlet; sin(pi*x) initial",config:b"nx=4;nt=4;alpha=0.1;dx=0.25;dt=0.05",environment:b"python=3.11;rust=stable;benchmark=ftcs-v1"};
 fn payload()->String{
  let alpha=0.1f64;let dx=0.25f64;let dt=0.05f64;let r=alpha*dt/(dx*dx);
  let mut u=vec![vec![0.0f64;5];5];for i in 0..=4{u[0][i]=(std::f64::consts::PI*i as f64/4.0).sin()}u[0][0]=0.;u[0][4]=0.;
  for n in 0..4{for i in 1..4{u[n+1][i]=u[n][i]+r*(u[n][i-1]-2.*u[n][i]+u[n][i+1]);}}
  let artifacts=[("solver",A.solver),("contract",A.contract),("config",A.config),("environment",A.environment)];
  let bindings=artifacts.iter().map(|(k,v)|(format!("{k}_sha256"),serde_json::Value::String(super::sha(v)))).collect::<serde_json::Map<_,_>>();
  let solution=u.iter().map(|row|serde_json::Value::Array(row.iter().map(|x|serde_json::Value::String(format!("{x:.17}"))).collect())).collect::<Vec<_>>();
  let mut p=serde_json::json!({"schema_version":1,"physics":{"alpha":"0.10000000000000001","dx":"0.25","dt":"0.050000000000000003","residual_tolerance":"1e-12","initial_tolerance":"1e-10","boundary_tolerance":"1e-12","grid_tolerance":"1e-12","max_stability_number":"0.5"},"grid":{"nx":4,"nt":4},"solution":solution,"bindings":bindings,"complete":true});
  let mut s=String::new();super::canon(&p,&mut s).unwrap();p["payload_sha256"]=serde_json::Value::String(super::sha(s.as_bytes()));p.to_string()
 }
 fn resign(p:&mut serde_json::Value){p.as_object_mut().unwrap().remove("payload_sha256");let mut s=String::new();super::canon(p,&mut s).unwrap();p["payload_sha256"]=serde_json::Value::String(super::sha(s.as_bytes()));}
 #[test]fn rejects_duplicate_json_keys(){let raw=r#"{"schema_version":1,"schema_version":1}"#;assert!(verify_heat_payload(raw,&A).unwrap_err().contains("duplicate JSON key"));}
 #[test]fn rejects_negative_zero_integer_encoding(){let raw=r#"{"schema_version":-0}"#;assert!(verify_heat_payload(raw,&A).is_err());}
 #[test]fn rejects_integer_outside_u64_range(){let raw=r#"{"schema_version":18446744073709551616}"#;assert!(verify_heat_payload(raw,&A).is_err());}

 #[test]
 fn executes_shared_canonical_json_vectors() {
  let catalogue:serde_json::Value=serde_json::from_str(include_str!("../../fixtures/heat/canonical_vectors.json")).unwrap();
  assert_eq!(catalogue["schema_version"],1);
  for vector in catalogue["vectors"].as_array().unwrap() {
   let raw=vector["raw"].as_str().unwrap();
   let valid=vector["valid"].as_bool().unwrap();
   let mut deserializer=serde_json::Deserializer::from_str(raw);
   let result: Result<String, String> = match StrictValue::deserialize(&mut deserializer) {
    Ok(value) => deserializer.end().map_err(|e| e.to_string()).and_then(|_| {
     let mut out = String::new();
     super::canon(&value.0, &mut out)?;
     Ok(out)
    }),
    Err(error) => Err(error.to_string()),
   };
   if valid {
    assert_eq!(result.unwrap(),vector["canonical"].as_str().unwrap(), "{}",vector["id"]);
   } else {
    assert!(result.is_err(),"{}",vector["id"]);
   }
  }
 }
 #[test]
 fn executes_shared_decimal_string_grammar_vectors() {
  let catalogue:serde_json::Value=serde_json::from_str(include_str!("../../fixtures/heat/decimal_vectors.json")).unwrap();
  assert_eq!(catalogue["schema_version"],1);
  for vector in catalogue["vectors"].as_array().unwrap() {
   let value=vector["value"].as_str().unwrap();
   let valid=vector["valid"].as_bool().unwrap();
   assert_eq!(super::valid_decimal(value),valid,"{}",value);
   if valid {assert!(value.parse::<f64>().unwrap().is_finite(),"{}",value);}
  }
 }
 #[test]fn accepts_reference(){assert!(verify_heat_payload(&payload(),&A).unwrap().accepted)}
 #[test]
 fn accepts_shared_python_golden_payload() {
  let raw=include_str!("../../fixtures/heat/reference_payload.json");
  let parsed:serde_json::Value=serde_json::from_str(raw).unwrap();
  assert_eq!(parsed["payload_sha256"],"69d2160389fe528b4d49e792009c4de1d1ecfafd1b4231aec2ef05a1512adcbd");
  let result=verify_heat_payload(raw,&A).unwrap();
  assert!(result.accepted,"{:?}",result.reasons);
 }
 #[test]fn rejects_wrong_sign(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();for row in p["solution"].as_array_mut().unwrap().iter_mut().skip(1){for x in row.as_array_mut().unwrap().iter_mut().skip(1).take(3){let v=x.as_str().unwrap().parse::<f64>().unwrap();*x=serde_json::Value::String(format!("{:.17}",-v));}}resign(&mut p);let r=verify_heat_payload(&p.to_string(),&A).unwrap();assert!(r.reasons.contains(&"discrete_pde_residual_exceeded".into()));}
 #[test]fn rejects_wrong_scale(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();for row in p["solution"].as_array_mut().unwrap(){for x in row.as_array_mut().unwrap().iter_mut().skip(1).take(3){let v=x.as_str().unwrap().parse::<f64>().unwrap();*x=serde_json::Value::String(format!("{:.17}",1.1*v));}}resign(&mut p);let r=verify_heat_payload(&p.to_string(),&A).unwrap();assert!(r.reasons.contains(&"initial_condition_mismatch".into()));}
 #[test]fn rejects_initial(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["solution"][0][2]="0.5".into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).unwrap().reasons.contains(&"initial_condition_mismatch".into()));}
 #[test]fn rejects_boundary(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["solution"][2][0]="0.01".into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).unwrap().reasons.contains(&"boundary_condition_mismatch".into()));}
 #[test]fn rejects_unstable(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["physics"]["dt"]="1".into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).unwrap().reasons.contains(&"stability_limit_exceeded".into()));}
 #[test]fn rejects_grid_spacing_mismatch(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["physics"]["dx"]="0.3".into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).unwrap().reasons.contains(&"grid_spacing_mismatch".into()));}
 #[test]fn rejects_integer_wire_solution_value(){let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["solution"][0][1]=1.into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).is_err());}
 #[test]fn rejects_relaxed_verifier_policy(){for(field,value)in[("alpha","0.2"),("residual_tolerance","1"),("max_stability_number","2")]{let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();p["physics"][field]=value.into();resign(&mut p);assert!(verify_heat_payload(&p.to_string(),&A).is_err());}}
 #[test]
 fn executes_every_shared_adversarial_case() {
  let catalogue:serde_json::Value=serde_json::from_str(include_str!("../../fixtures/heat/adversarial.json")).unwrap();
  let cases=catalogue["cases"].as_array().unwrap();
  assert_eq!(catalogue["schema_version"],1);
  assert_eq!(cases.len(),9);
  for case in cases {
   let mutation=case["mutation"].as_str().unwrap();
   let expected=case["expected_reason"].as_str().unwrap();
   let mut p:serde_json::Value=serde_json::from_str(&payload()).unwrap();
   match mutation {
    "reverse_diffusion_update" => {for row in p["solution"].as_array_mut().unwrap().iter_mut().skip(1){for x in row.as_array_mut().unwrap().iter_mut().skip(1).take(3){let v=x.as_str().unwrap().parse::<f64>().unwrap();*x=serde_json::Value::String(format!("{:.17}",-v));}}},
    "scale_solution_by_1_1" => {for row in p["solution"].as_array_mut().unwrap(){for x in row.as_array_mut().unwrap().iter_mut().skip(1).take(3){let v=x.as_str().unwrap().parse::<f64>().unwrap();*x=serde_json::Value::String(format!("{:.17}",1.1*v));}}},
    "corrupt_initial_interior_value" => p["solution"][0][2]="0.5".into(),
    "corrupt_boundary_value" => p["solution"][2][0]="0.01".into(),
    "increase_dt_above_ftcs_limit" => p["physics"]["dt"]="1".into(),
    "change_dx_without_changing_domain" => p["physics"]["dx"]="0.3".into(),
    "change_alpha_from_pinned_policy" => p["physics"]["alpha"]="0.2".into(),
    "increase_residual_tolerance" => p["physics"]["residual_tolerance"]="1".into(),
    "increase_stability_limit" => p["physics"]["max_stability_number"]="2".into(),
    other => panic!("unknown shared fixture mutation: {other}"),
   }
   resign(&mut p);
   let result=verify_heat_payload(&p.to_string(),&A);
   if expected=="policy_rejection" {assert!(result.is_err(),"{mutation}");}
   else {let report=result.unwrap();assert!(!report.accepted,"{mutation}");assert!(report.reasons.iter().any(|r|r==expected),"{mutation}: {:?}",report.reasons);}
  }
 }
}

}
pub use heat_equation::{verify_heat_payload, HeatArtifacts, HeatVerification};

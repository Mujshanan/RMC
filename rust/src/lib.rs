//! Deterministic runtime implementation of the RMC certificate gate.
//!
//! This crate checks the gate facts supplied to it. It does not independently
//! recompute PDE probes, coefficients, residuals, or stability properties.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CertificateFacts {
    pub complete: bool,
    pub rank_full: bool,
    pub well_conditioned: bool,
    pub residual_within_tolerance: bool,
    pub coefficients_match: bool,
    pub obligations_pass: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Verdict {
    Accept,
    Abstain,
}

#[must_use]
pub const fn all_gates_pass(facts: CertificateFacts) -> bool {
    facts.complete
        && facts.rank_full
        && facts.well_conditioned
        && facts.residual_within_tolerance
        && facts.coefficients_match
        && facts.obligations_pass
}

#[must_use]
pub const fn decide_certificate(facts: CertificateFacts) -> Verdict {
    if all_gates_pass(facts) {
        Verdict::Accept
    } else {
        Verdict::Abstain
    }
}

#[cfg(test)]
mod tests {
    use super::{decide_certificate, CertificateFacts, Verdict};

    const PASSING: CertificateFacts = CertificateFacts {
        complete: true,
        rank_full: true,
        well_conditioned: true,
        residual_within_tolerance: true,
        coefficients_match: true,
        obligations_pass: true,
    };

    #[test]
    fn accepts_only_when_all_six_gates_pass() {
        assert_eq!(decide_certificate(PASSING), Verdict::Accept);
    }

    #[test]
    fn each_failed_gate_forces_abstention() {
        let cases = [
            CertificateFacts {
                complete: false,
                ..PASSING
            },
            CertificateFacts {
                rank_full: false,
                ..PASSING
            },
            CertificateFacts {
                well_conditioned: false,
                ..PASSING
            },
            CertificateFacts {
                residual_within_tolerance: false,
                ..PASSING
            },
            CertificateFacts {
                coefficients_match: false,
                ..PASSING
            },
            CertificateFacts {
                obligations_pass: false,
                ..PASSING
            },
        ];

        for facts in cases {
            assert_eq!(decide_certificate(facts), Verdict::Abstain);
        }
    }
}

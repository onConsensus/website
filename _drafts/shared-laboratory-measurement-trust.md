---
title: "What Makes a Shared Laboratory Measurement Trustworthy?"
subtitle: "A temperature-calibration case follows the people, institutions and uncertainty evidence that give a signed laboratory report its meaning."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["trust-architecture", "metrology", "case-study"]
excerpt: "A temperature-calibration case follows the people, institutions and uncertainty evidence that give a signed laboratory report its meaning."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Two manufacturers share a laboratory that checks temperature probes used in materials testing. A signed report says that one probe reads 0.40 °C high near 50 °C. The manufacturers can verify the document's integrity and identify its authorized issuer. They still need evidence that the laboratory compared the right instruments, followed an appropriate procedure and understood the uncertainty of the result.

This illustrative case treats trust as a set of connected responsibilities. All readings, limits and incidents are invented. The example neither certifies a laboratory nor demonstrates that a real instrument meets a specification.

## Give the claim a precise object

The laboratory first defines the quantity being measured: the probe's indication error near 50 °C, at a stated immersion depth, after a stated stabilization procedure. That is narrower than claiming that every future reading from the probe will be accurate throughout its operating range.

Metrological traceability is a property of a **measurement result**. Supporting it requires a documented chain of calibrations linking the result to a specified reference, with uncertainty contributions through that chain. NIST explicitly cautions that possession of an instrument calibrated by NIST does not automatically establish traceability of subsequent results. NIST also separates the provider's responsibility to support its claim from the user's responsibility to assess that claim.[^nist]

For the manufacturers, the reference thermometer's certificate is therefore one piece of evidence. They also need the comparison procedure, the reference correction actually applied, instrument identities, relevant environmental conditions and the calculation that produced the reported result. A certificate number cannot answer whether the operator used the correct probe.

Calibration establishes a relationship between reference values and indications, including uncertainty. Adjustment changes a measuring system's behavior. The VIM distinguishes these operations.[^vim] A laboratory can report that the probe reads high without changing its electronics. The customer must know whether the report describes the instrument before adjustment, after adjustment or both.

## Distribute responsibility across the evidence

The proposed arrangement assigns responsibilities explicitly:

| Participant | Evidence or decision contributed | Boundary of that contribution |
| --- | --- | --- |
| Reference provider | Reference value, uncertainty and calibration evidence | Does not observe the later comparison |
| Technician | Raw observations, setup identity and procedure execution | Cannot independently establish every upstream claim |
| Technical reviewer | Measurement model, corrections and uncertainty review | Needs access to the underlying records |
| Accreditation body | Assessment of competence for specified activities | Scope must match the service being purchased |
| Manufacturer | Intended use, tolerance and acceptance rule | Must assess whether the result supports its decision |
| Laboratory manager | Resources, release authority and corrective action | Must permit an inconvenient result to be challenged |

This is an architecture of trust because each participant supplies something another participant must evaluate. Giving the technician a signing key does not transfer the reviewer's scientific judgment to that key. Nor should the reviewer depend on an unexplained spreadsheet total when the raw observations are available.

The manufacturers propose a release process in which the operator cannot approve their own completed report. This is a governance choice for the case. Its value depends on whether the reviewer can question the method, delay release and obtain a repeat measurement without commercial pressure overriding that judgment.

## Make the uncertainty calculation inspectable

Suppose five comparisons give these probe indications minus corrected reference readings, in degrees Celsius:

`0.36, 0.42, 0.40, 0.38, 0.44`.

Their mean is 0.400 °C. The sample standard deviation is approximately 0.03162 °C, giving a standard uncertainty of the mean of 0.01414 °C if the random fluctuations are independent and conditions remain stable.

For this reduced model, assume the reference certificate reports expanded uncertainty 0.10 °C with coverage factor two. Also assume an independently characterized spatial difference between the two probe positions is bounded by ±0.06 °C and modeled by a rectangular distribution centered at zero. Treat these two components and the repeatability component as mutually uncorrelated, with sensitivity-coefficient magnitudes of one.

| Component | Assumption in this example | Standard uncertainty |
| --- | --- | ---: |
| Mean of repeated differences | Sample standard deviation divided by √5 | 0.01414 °C |
| Reference calibration | Expanded uncertainty 0.10 °C divided by its factor 2 | 0.05000 °C |
| Spatial temperature difference | Rectangular distribution over ±0.06 °C | 0.03464 °C |

The GUM describes combining standard uncertainties using the measurement model, including covariance where inputs are correlated.[^gum] Here the component variances are 0.0002, 0.0025 and 0.0012, expressed in squared degrees Celsius. Their sum is 0.0039, giving:

$$
\begin{aligned}
u_c &= \sqrt{0.0039}\,{}^\circ\mathrm{C}\\
&\approx 0.06245\,{}^\circ\mathrm{C}.
\end{aligned}
$$

The estimated additive correction is −0.400 °C. Choosing a coverage factor of two for this illustration gives expanded uncertainty approximately 0.125 °C. Assigning an exact 95% coverage probability would require further distributional justification; choosing the multiplier alone does not establish it.[^gum]

The arithmetic assumes other effects, including reference drift, resolution, self-heating and temporal mismatch, are negligible. A real laboratory would have to justify those exclusions and establish the spatial bound. The calculation is deliberately conditional, rather than a complete temperature-calibration procedure.

One useful consequence follows immediately: taking more readings does not divide the reference calibration uncertainty by the square root of the number of observations. That uncertainty is shared across the comparisons. Even with negligible random scatter, the two remaining components impose a standard uncertainty of about 0.06083 °C under this model. Repetition cannot repair the wrong reference correction or an uncharacterized setup.

## Agree what the result permits someone to conclude

Suppose the manufacturers specify a maximum indication-error magnitude of 0.50 °C. They propose accepting the probe only when the entire reported expanded interval lies within the tolerance. Using the unrounded calculation, the upper end is about 0.525 °C, so this result does not qualify for acceptance under their rule. That also does not prove the actual error exceeds the tolerance.

Incorrectly dividing the common reference uncertainty by √5 would instead give expanded uncertainty about 0.0872 °C and an upper end of 0.4872 °C, reversing the decision. The reviewer must therefore check which contributions can actually be reduced by repetition.

This is an explicitly chosen decision rule, not a universal requirement. A different rule allocates uncertainty-related decision risk differently. The parties should agree the rule before seeing the result and report it with any acceptance statement.

A manufacturer may instead apply the −0.400 °C correction in subsequent measurements. Those later results still need their own uncertainty evaluation, including relevant changes in conditions and instrument behavior. A correction determined near 50 °C cannot simply establish performance at every other temperature.

## Check competence at the relevant scope

UKAS describes laboratory competence in terms that include staff qualifications and experience, equipment, methods, quality assurance, recording and facilities. Its assessment process includes reviewing records, interviewing staff and witnessing activities.[^competence] These forms of evidence address whether a laboratory can perform the work consistently; a document signature alone addresses a much narrower question.

Accreditation is attached to specified activities. UKAS identifies the accreditation schedule as the statement of the activities covered.[^scope] In this case, procurement should check the relevant temperature activity, method, range, location and stated measurement capability. A laboratory's accredited work in another field does not establish that this comparison falls within its scope.

The customer also needs to examine the particular report. Even a suitable scope cannot substitute for the actual reported uncertainty, the identified instrument and the conditions under which it was measured. The proposed lab retains training records, procedure versions and evidence that staff can perform infrequent work competently, so another reviewer can reconstruct the basis for release.

## Make correction part of the system

Now suppose a setup photograph shows that the probe was immersed only 30 millimeters, while the procedure required 100. The spatial characterization used in the budget does not cover that arrangement. Every signature remains valid, and the five readings still average to 0.400. The evidence supporting the measurement model has changed.

For this case, the laboratory should place affected results under review, preserve the original records and determine which comparisons used the same setup. It should investigate the influence of the deviation, repeat the work under an appropriate validated procedure where needed, and communicate which earlier reports remain usable. Silently replacing the PDF would destroy part of the evidence recipients need.

An amended report should identify the report it supersedes and explain the change. Each manufacturer must then assess the effect on decisions that relied on the earlier result. The lab can redesign the fixture, improve the setup check and verify that the corrective action works in practice. Retraining attendance alone would not demonstrate that the positioning problem has stopped recurring.

The resulting trust architecture includes a way to discover and correct error. Its strength comes from people with defined authority, methods tied to evidence, uncertainty that can be recomputed, and recipients able to challenge a result. The signed report connects those responsibilities to a particular record; the laboratory and its users must supply the reasons to rely on what the record says.

[^nist]: Antonio Possolo, Sally S. Bruce and Robert L. Watters, Jr., *Metrological Traceability: Frequently Asked Questions and NIST Policy*, NIST Technical Note 2156, May 2021, §3.2 and §§5.1.1, 5.1.6–5.1.8, 5.4.3: <https://nvlpubs.nist.gov/nistpubs/TechnicalNotes/NIST.TN.2156.pdf>. The institutional responsibilities and numerical laboratory case developed here are illustrative analysis, not a claim of NIST certification.

[^vim]: Joint Committee for Guides in Metrology, *International vocabulary of metrology — Basic and general concepts and associated terms*, JCGM 200:2012, VIM3 §2.39, especially notes 1–2 on corrections, adjustment and verification: <https://jcgm.bipm.org/vim/en/2.39.html>; §2.41 on metrological traceability and its limits: <https://jcgm.bipm.org/vim/en/2.41.html>. Online entries inspected December 6, 2026.

[^gum]: Joint Committee for Guides in Metrology, *Evaluation of measurement data — Guide to the expression of uncertainty in measurement*, JCGM 100:2008, corrected version 2010, §§4.2.1–4.2.3 (repeated observations), §4.3.7 (rectangular distribution), §§5.1–5.2 (propagation and correlation), and §§6.2–6.3 (expanded uncertainty and coverage): <https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf>. The readings, assumed uncertainty components, tolerance and decision rule are original examples.

[^competence]: UKAS, “Laboratory accreditation,” the listed factors in technical competence: <https://www.ukas.com/accreditation/standards/laboratory-accreditation/>; “How to get UKAS Accreditation,” the initial assessment and assessment-practice sections: <https://www.ukas.com/accreditation/about/how-to-get-ukas-accreditation/>. Official documentation checked December 6, 2026. No actual laboratory accreditation is asserted here.

[^scope]: UKAS, “Extending or amending accreditation,” introductory definition of the scope/schedule and examples of changes: <https://www.ukas.com/customer-area/extending-amending-accreditation/>; “Frequently Asked Questions,” questions 7 and 10 on competence, specific services and accreditation schedules: <https://www.ukas.com/faqs/>. Official primary-source text inspected December 6, 2026.

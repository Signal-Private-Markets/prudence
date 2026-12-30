# Contributing

Participants must follow the [Code of Conduct](CODE_OF_CONDUCT.md). It defines community standards and a structured process for reporting and reviewing concerns. Send concerns privately to admin@signalprivatemarkets.com.

Accepted contributions are licensed under Apache 2.0. The contribution process distinguishes authorized internal development by Signal Private Markets Infrastructure, Inc. (Signal) from contributions made independently by external contributors.

## Internal contributions — recorded authorization

An internal contribution is work submitted under Signal's direction by an authorized officer, employee or expressly authorized contractor, where Signal owns the relevant work or holds sufficient rights under applicable agreements to submit it under Apache 2.0. A job title, affiliation, use of Signal's systems or participation in a project does not by itself establish internal status.

Internal commits do not require an individual Developer Certificate of Origin (DCO) sign-off on every commit. Instead, before merge, an authorized Signal representative records in the pull request (or a referenced approval record) that:

- the contribution is within the scope of authorized Signal development;
- Signal owns the relevant work or has sufficient rights to submit it under Apache 2.0; and
- the contribution has been reviewed under the project's governance and applicable license requirements.

One recorded authorization may cover the related internal commits in a pull request. The approval record identifies the responsible representative and the contribution or commit range covered. It need not publicly disclose confidential IP or employment agreements. AI-assisted work, where eligible, is submitted under the accountability of an authorized Signal representative; the use of an AI tool is not an independent certification of rights.

## External contributions — DCO sign-off

External contributors must provide a [Developer Certificate of Origin](https://developercertificate.org/) (DCO) sign-off on each of their commits, certifying that they have the right to submit their contributions under the project's license:

```
Signed-off-by: Your Name <you@example.com>
```

`git commit -s` adds the sign-off. External contributions without the required sign-offs are not merged. A maintainer must not sign on an external contributor's behalf.

Mixed pull requests follow both routes: recorded authorization for qualifying internal contributions and individual DCO sign-offs for external contributions. If ownership, authorization or contributor classification is uncertain, resolve it before merge; the internal route cannot be used to bypass the DCO for external work.

## Before submitting

1. Run the tests: `python -m unittest discover -s validate`.
2. Validate any example you add or change using the validator for its declared version. For v0.1: `python validate/prudence_validate.py <file>`. For the v0.2 development draft, use `python validate/prudence_validate_versioned.py <file>`.
3. Use synthetic data only. Do not include real institutional records, personal data, or third-party material you cannot license under Apache 2.0.
4. Add an entry to `CHANGELOG.md`.

The process for review and approval is in `GOVERNANCE.md`. Contributors are credited in `CHANGELOG.md` and in the project's contributor record. Recognition is non-financial.

Contributors retain copyright unless separately agreed. Neither DCO sign-off nor recorded internal authorization transfers copyright or supersedes applicable IP agreements. Accepted contributions are licensed under Apache 2.0 to everyone, including competing commercial implementers. Signal may use contributions in its commercial implementations under that license. Contributions create no automatic right to payment, equity, royalties or revenue participation; any such arrangement must be agreed separately.

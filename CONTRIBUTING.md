# Contributing

PRUDENCE's public core and accepted contributions are licensed under Apache 2.0. Participants must follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Signal-directed development

Signal grants standing development authorization for work within the public PRUDENCE core directed by its authorized officers and performed by its authorized officers, employees or expressly authorized contractors. Eligible AI-assisted work is covered under the accountability of the responsible authorized human. Work is eligible only where Signal owns the relevant contribution or has sufficient rights to submit it under Apache 2.0.

Signal maintains the contributor's authorization, scope and applicable IP or licensing basis in its ordinary corporate or project records. Establish these once when the contributor joins or the scope is authorized; revisit them only when the scope, contributor, rights or source material changes, or a rights question arises. Confidential underlying agreements need not be made public.

No individual Developer Certificate of Origin (DCO) sign-off, repeated founder certification, or separate authorization per commit or pull request is required for eligible internal work. Maintainers verify that the work falls within standing authorization and established rights. If a contribution introduces independently owned material, uncertain rights or work outside the authorized scope, resolve that exception before merging. Access to the repository or organizational affiliation alone is not proof of rights.

## Independent external contributions

External contributors provide a [Developer Certificate of Origin](https://developercertificate.org/) (DCO) sign-off on each commit, certifying their right to submit that work:

```
Signed-off-by: Your Name <you@example.com>
```

Use `git commit -s`. Maintainers must not sign on behalf of an external contributor. Mixed contributions apply the appropriate route to each contributor and material; the internal route cannot waive an external contributor's sign-off or resolve uncertain rights.

## Submitting changes

- Use a pull request describing the change and its impact. Include tests, synthetic examples and a changelog entry when applicable.
- Install full development dependencies with `python -m pip install -r requirements-registry.txt`. Run the relevant validator and regression suite: `python -m unittest discover -s validate`. Use `python validate/prudence_validate.py FILE` for v0.1 or `python validate/prudence_validate_versioned.py FILE` for v0.2. Finalized v0.2 institutional records also require an independently anchored checkpoint.
- Keep confidential data and real institutional records outside the public repository. Do not submit third-party material without sufficient rights.

See [GOVERNANCE.md](GOVERNANCE.md) for risk-proportionate review and publication. Contributors receive attribution. Neither DCO nor standing authorization transfers copyright or supersedes IP agreements. Accepted contributions are available under Apache 2.0, including commercial use; participation does not create entitlement to payment, equity, royalties or revenue participation absent a separate agreement.

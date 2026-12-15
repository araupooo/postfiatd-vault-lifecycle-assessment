# Postfiatd vault lifecycle and share-accounting assessment

Pinned upstream: postfiatorg/postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`. All file:line citations are at this commit, verified in a local checkout of the pinned commit.

Labels: [source-derived] = read directly from pinned source; [modelled] = deterministic harness model of that source, not a live node run; [unsupported] = not established by this pack.

## Source inventory [source-derived]
- `src/xrpld/app/tx/detail/VaultCreate.cpp#L40-L50` checkExtraFeatures: requires featureMPTokensV1; DomainID requires featurePermissionedDomains.
- `VaultCreate.cpp#L58-L102` preflight: data length, withdrawal policy must be vaultStrategyFirstComeFirstServe (L68), DomainID only on private vaults (L76), AssetsMaximum non-negative (L82), metadata length bounds (L89), Scale only for IOU assets and <= vaultMaximumIOUScale (L96-L99), else temMALFORMED.
- `VaultCreate.cpp#L105-L141` preclaim: pseudo-account-issued assets rejected tecWRONG_ASSET (L120, prevents un-clawbackable nested shares), frozen asset tecFROZEN/tecLOCKED (L125), missing domain tecOBJECT_NOT_FOUND (L132), pseudo-account address collision terADDRESS_COLLISION.
- `src/xrpld/app/tx/detail/VaultDeposit.cpp#L38-L49` zero vault ID temMALFORMED, non-positive amount temBAD_AMOUNT.
- `VaultDeposit.cpp#L52-L148` preclaim: missing vault tecNO_ENTRY (L57), wrong asset tecWRONG_ASSET (L63), frozen asset/shares tecFROZEN/tecLOCKED (L106-L110), private-vault non-owner needs domain credentials else tecNO_AUTH (L112-L130), insufficient funds tecINSUFFICIENT_FUNDS (L146).
- `VaultDeposit.cpp#L215-L267` share accounting: assetsToSharesDeposit computed before transfer, zero shares tecPRECISION_LOSS (L228), assets taken never exceeds offered, overflow tecPATH_DRY (L253), AssetsMaximum cap tecLIMIT_EXCEEDED (L267).
- `src/xrpld/app/tx/detail/VaultWithdraw.cpp#L35-L54` preflight amount/flag checks; `#L57-L111` preclaim missing vault/wrong asset; `#L140-L214` shares-to-assets conversion, tecPRECISION_LOSS (L156), tecPATH_DRY (L186), tecINSUFFICIENT_FUNDS (L198/L214).
- `src/xrpld/app/tx/detail/VaultDelete.cpp#L33-L96` owner-only (tecNO_PERMISSION L54), nonzero AssetsAvailable/AssetsTotal/outstanding shares tecHAS_OBLIGATIONS (L60/L66/L93).
- `src/xrpld/app/tx/detail/VaultSet.cpp#L45-L170` owner-only updates (tecNO_PERMISSION L93/L112), limit checks tecLIMIT_EXCEEDED (L170).
- `src/xrpld/app/tx/detail/VaultClawback.cpp#L37-L237` clawback amount/asset/permission checks (tecWRONG_ASSET L108, tecNO_PERMISSION L124-L228, tecLIMIT_EXCEEDED L157); precision loss tecPRECISION_LOSS (L405).

## Harness cases [modelled]
Deterministic model in `harness/vault.py`, unedited output in `evidence/harness.log`, fresh-clone transcript in `evidence/transcript.txt`. 34 cases:
create-public, create-private-domain, create-domain-public-rejected, create-bad-policy, create-scale-mpt-rejected, create-pseudo-issuer-asset, create-frozen-asset, create-amendment-off, first-deposit-1to1, second-deposit, deposit-wrong-asset, deposit-zero, deposit-insufficient, deposit-over-maximum, yield-accrues, deposit-at-higher-price, withdraw-partial, withdraw-too-many-shares, loss-socialized, withdraw-after-loss, clawback-by-issuer, clawback-unauthorized, delete-with-obligations, delete-non-owner, private-deposit-unauthorized, private-deposit-owner, precision-loss-tiny-deposit, withdraw-illiquid, delete-empty-vault, deposit-after-delete, resource-exhaustion-100-depositors, account-delete-owner-modelled, shrunk-manifest, manifest-tamper (full SHA-256 digests printed).

## Findings
1. **HIGH** [modelled] Share price socializes gains and losses pro-rata: after yield, new deposits buy fewer shares; after loss, every share redeems less, with first-come-first-serve withdrawal (the only permitted policy, VaultCreate.cpp#L68) advantaging early withdrawers when assets_available < assets_total. Remediation: disclose FCFS liquidity risk; monitor available/total ratio.
2. **MEDIUM** [source-derived] Rounding is guarded but lossy at extremes: zero-share deposits and zero-asset withdrawals fail tecPRECISION_LOSS rather than silently taking funds (VaultDeposit.cpp#L228, VaultWithdraw.cpp#L156), and assets taken never exceeds offered. Remediation: quote exact shares/assets in clients, especially for high-price vaults and IOU scale.
3. **MEDIUM** [source-derived] Private vaults rely on domain credentials for non-owner depositors because the share issuer is a pseudo-account that cannot grant authorization (VaultDeposit.cpp#L112-L130). Remediation: test credential expiry paths; owner is always authorized.
4. **LOW** [source-derived] Nested pseudo-account assets (other vault shares, AMM LP) cannot seed a vault (VaultCreate.cpp#L120), limiting composability to keep clawback possible. Remediation: none; document.
5. **LOW** [modelled] Deletion requires fully empty vault (assets and shares zero) and owner signature; resource use scales with depositors holding share tokens. Remediation: wind-down checklist.
6. **INFO** [unsupported] Live amendment activation (MPTokensV1/PermissionedDomains), exact Number/scale rounding at production magnitudes, loan-broker integration losses, and pseudo-account deletion interplay are not measured here.

## Claim-to-evidence index
- Create/amendments: [source-derived] VaultCreate.cpp#L40-L141; cases create-public, create-private-domain, create-domain-public-rejected, create-bad-policy, create-scale-mpt-rejected, create-pseudo-issuer-asset, create-frozen-asset, create-amendment-off.
- Deposit/share accounting: [source-derived] VaultDeposit.cpp#L38-L267; cases first-deposit-1to1, second-deposit, deposit-wrong-asset, deposit-zero, deposit-insufficient, deposit-over-maximum, deposit-at-higher-price, precision-loss-tiny-deposit.
- Withdraw/liquidity: [source-derived] VaultWithdraw.cpp#L35-L214; [modelled] cases withdraw-partial, withdraw-too-many-shares, withdraw-illiquid, withdraw-after-loss.
- Loss socialization: [modelled] cases yield-accrues, loss-socialized — Finding 1.
- Clawback: [source-derived] VaultClawback.cpp#L37-L237; cases clawback-by-issuer, clawback-unauthorized.
- Private/domain: [source-derived] VaultDeposit.cpp#L112-L130; cases private-deposit-unauthorized, private-deposit-owner.
- Delete/account deletion: [source-derived] VaultDelete.cpp#L33-L96; cases delete-with-obligations, delete-non-owner, delete-empty-vault, deposit-after-delete; [modelled] account-delete-owner-modelled.
- Resource exhaustion: [modelled] case resource-exhaustion-100-depositors.
- Manifest guards: [modelled] cases shrunk-manifest, manifest-tamper, full digests in evidence/harness.log.

## Reproduction
`git clone <repo> && cd <repo> && sha256sum -c evidence/SHA256SUMS && bash run_all.sh; echo exit=$?` — see `evidence/transcript.txt`. CI verifies the committed manifest before regeneration. Exit 0, `harness=PASS`.

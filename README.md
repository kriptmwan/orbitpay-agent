# OrbitPay Agent

Guarded AI-agent payments on Stellar testnet. An agent wallet with hard
guardrails — per-payment cap, daily budget, recipient allowlist — that pays
an invoice as one atomic split transaction: freelancer share, platform fee,
and a savings-vault slice, with the invoice id as the transaction memo.

## Why
AI agents that can pay need brakes, not just keys. OrbitPay enforces the
brakes before signing: oversized payments, budget overruns, and
non-allowlisted recipients are blocked locally and never reach the network.

## Run
```bash
python3 -m venv .venv && .venv/bin/pip install stellar-sdk
.venv/bin/python orbitpay.py init          # create + friendbot-fund testnet wallets
.venv/bin/python orbitpay.py pay 50 INV-2026-001
.venv/bin/python orbitpay.py pay 999 INV-BIG   # blocked by per-payment cap
.venv/bin/python orbitpay.py status
```

## Testnet proof
- Agent wallet: `GAM2WAQWEXMSQC75GRZQXA6NTEKFZ5KTAY2JWMOCI2SINAGYP3OMEHDU`
  (funded 10,000 XLM via friendbot, verified on Horizon testnet)
- Freelancer: `GDHCSOHW4QRPFOEBRXL4DNAOXFRGGTAKEMLJALTA4PIC3EXDL7ZEDAU2`
- Savings vault: `GDZFU4XBULTC3JLO35KXKADOEVKHAY2ZAQVD3EZNJUFDIF7VTTXZWRKM`
- Guardrail block verified locally: 999 XLM payment refused by cap.
- First split-payment tx (50 XLM, INV-2026-001, freelancer 44 + vault/fee 6):
  `fa2d958591eb945e28bc1bbc8c274be8da199f0e01e655ae26a93886395ae80d`
  https://stellar.expert/explorer/testnet/tx/fa2d958591eb945e28bc1bbc8c274be8da199f0e01e655ae26a93886395ae80d
- Second split-payment tx (1 XLM, INV-2026-002, freelancer 0.88 + vault/fee 0.12),
  submitted via direct Horizon POST (SDK submit hung on the build VM):
  `5484118eb5ed6ca36331eda0a99613cc008961b1d234835a9109747793d03d97`
  https://stellar.expert/explorer/testnet/tx/5484118eb5ed6ca36331eda0a99613cc008961b1d234835a9109747793d03d97

## Honest status
Work-in-progress baseline built during Stellar Hacks: Full Orbit.
No Soroban contract yet; payments are classic Stellar payment operations.

# Real-World SMS Evaluation Benchmark Set

> **Purpose:** Held-out diagnostic evaluation set for modern real-world SMS generalization (Indian & global transactional + promotional + scam SMS patterns).  
> **Strict Isolation Rule:** NEVER include these rows in training (`data/raw/`) or hyperparameter tuning. Use only for post-training evaluation.

---

## Composition (`40` Messages Total: `20` HAM / `20` SPAM)

| Category | Label | Count | Description |
| :--- | :---: | :---: | :--- |
| `otp` | `ham` | 5 | Legitimate 6-digit login/transaction OTPs (Zomato, Amazon, Swiggy, HDFC, UPI) |
| `banking_alert` | `ham` | 5 | Legitimate debit/credit, card, statement, and SIP notifications (`Rs.` / `INR`) |
| `delivery` | `ham` | 5 | Legitimate shipment, courier, and food-order delivery updates |
| `personal` | `ham` | 5 | Ordinary everyday interpersonal SMS messages |
| `promotional` | `spam` | 5 | Unsolicited commercial/telecom/loan/discount promos with links |
| `cashback` | `spam` | 5 | Unsolicited recharge/wallet/bill cashback offers (`Rs.` + URL) |
| `lottery` | `spam` | 5 | Prize/lucky-draw/SIM lottery scams |
| `phishing` | `spam` | 5 | KYC/bank-block/parcel-fee/tax-refund credential phishing links |

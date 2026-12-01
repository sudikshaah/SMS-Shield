# Supplemental Modern SMS Training Dataset (`author_synthetic_modern_sms_v1`)

> **Purpose:** Addresses the 2011 UCI SMS Spam Collection domain/era gap by supplying balanced modern transactional and promotional/phishing SMS patterns.  
> **Provenance & Usage Rights:** 100% original synthetic educational examples authored specifically for `NLP-04 SMS Shield` (no scraped user PII, no third-party copyrighted corpora).  
> **Isolation Guarantee:** Completely disjoint from `data/evaluation/real_world_sms_eval.csv` (`0` overlapping rows) and does not copy manual user test strings.

---

## Labeling Policy & Assumptions

1. **HAM (`50` messages):**
   - `otp` (`15`): Transactional one-time passwords / 2FA codes requested for user login or payments, containing no unsolicited marketing or credential-harvesting links.
   - `banking_alert` (`15`): Automated debit/credit, NEFT/IMPS/UPI, card spend, SIP, statement, or ATM notices from financial/utility providers (`Rs.` / `INR`).
   - `delivery` (`10`): Order dispatch, courier tracking, food delivery, or confirmed appointment updates.
   - `personal` (`10`): Everyday interpersonal messages (including casual mentions of `"Good news!"`, `"recharge"`, `"Zomato"`, `"Rs."`).
2. **SPAM (`50` messages):**
   - `cashback` (`15`): Unsolicited commercial recharge/wallet/bill cashback blasts with promo URLs.
   - `promotional` (`15`): Unsolicited commercial sales, instant loans, credit cards, gambling bonuses, or discount blasts.
   - `phishing` (`12`): Fraudulent KYC/PAN/bank-block/parcel-fee/tax-refund/disconnection scams requesting urgent verification or payment via suspicious links.
   - `lottery` (`8`): Prize draws, lucky-SIM jackpots, and unclaimed cash scams.

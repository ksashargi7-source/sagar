---
title: Accounts live quality review
authority_level: 3

---# Independent review of the Accounts manuals for live ERP

**Pass, 93.3/100 against the single overall threshold of 90.** This decision covers 15 PDF/DOCX pairs and 254 PDF pages. The exact set combines D05, A01 and A03 from accounts-live-final-replacements with the other twelve pairs from accounts-live-review. The file hashes below define the accepted set.

Reviewed 11 November 2026. No required correction remains in this reviewed revision. The revised live approval procedures resolve the material environment differences identified after the UAT-only review.

## Evidence and procedure checks

- A01 p. 7 and D05 pp. 5 and 10 replace the UAT direct Submit instruction with the active Purchase Invoice Approvals Review route. The new live saved-draft figure identifies Purchase Invoice, Draft and the open Review action. Its final crop removes the partial supplier/document preview while preserving the action.
- A02 p. 7 and D05 pp. 5 and 12 describe the current Sales Invoice level route and retain the source-linked Department. Accounts - MM invoice rules and Finance - MM MR/PO rules are distinguished. The Accounts invoice bands in D05 match the saved live rule table.
- D05 pp. 4–5 names Accounts Manager for final Supplier Registration approval and for Payment Request. A12 p. 5 inserts Review → Approval Pending → Accounts Manager approval before any sending or payment-link action, with actual receipt recorded separately.
- Payment Entry and Journal Entry retain their verified live named roles and pending stages. Their Review recovery from Rejected is supported by the live definitions. Invoice and Payment Request recovery is described without inventing an unavailable Rejected-to-Draft action.
- A03 p. 10 now explicitly identifies the inspected UAT permission rule and directs the reader to confirm current live effective access. D05 separates independent business review from technical workflow permission. It preserves the company's customer checks, invoice evidence checks, reporting duties and hand-offs.
- Covers and document control identify live operating procedures with labeled UAT illustrations. Figure captions distinguish their source environment. UAT field examples remain visibly labeled, and the procedure tells the operator to check current company and source records.

The basic live Sales Invoice table supports the named states and actions. Its full transition-condition expression was not captured in the reviewed evidence. The revised prose therefore correctly directs readers to the applicable displayed stage and configured source-linked Department, and avoids guaranteeing a universal three-level chain. The fully captured Purchase Invoice conditions support its department/amount routing explanation.

## Scope and quality method

The fourteen function volumes cover the 104-function Accounts Home inventory, supplemented by the D05 department handbook. The review uses the supplied MiniMines series, original local D05, saved live workflow and department evidence, the preservation checklist and the agreed 100-point rubric.

I extracted text and checked the revised Word paragraph differences for all fifteen volumes, rendered and inspected page samples from each exact PDF, and inspected the changed approval pages in D05/A01/A02/A12. Image comparison against the previously accepted set identified the new Purchase Invoice figure as the material picture change. I inspected its final PDF crops and the final A03 attribution page. This independent sample complements the author's full-page rendering workflow.

The retained UAT figures support field orientation and examples. Their presence is disclosed in the manuals and in this decision. No destructive financial actions were required for this review. The publication files still need to match the hashes below when assembled or uploaded.

Landed Cost Voucher is outside the verified 104-function inventory and is excluded from this acceptance scope. Its earlier reviewer suggestion was withdrawn.

## Scores

The overall score is the arithmetic mean of the volume scores. Individual scores are diagnostic.

| Volume | Coverage /15 | Correctness /20 | Usability /15 | Roles /15 | Screens /15 | Structure /8 | Layout /7 | Controls /5 | Total /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D05 | 15 | 19 | 14 | 15 | 14 | 8 | 6 | 5 | 96 |
| A01 | 14 | 19 | 14 | 14 | 13 | 8 | 7 | 5 | 94 |
| A02 | 14 | 19 | 14 | 14 | 13 | 8 | 6 | 5 | 93 |
| A03 | 14 | 19 | 14 | 14 | 13 | 8 | 6 | 5 | 93 |
| A04 | 14 | 19 | 14 | 14 | 13 | 8 | 7 | 5 | 94 |
| A05 | 14 | 19 | 14 | 14 | 13 | 8 | 6 | 5 | 93 |
| A06 | 14 | 19 | 14 | 14 | 14 | 8 | 6 | 5 | 94 |
| A07 | 14 | 19 | 14 | 13 | 14 | 8 | 7 | 5 | 94 |
| A08 | 14 | 19 | 14 | 13 | 13 | 8 | 6 | 5 | 92 |
| A09 | 14 | 19 | 14 | 13 | 13 | 8 | 5 | 5 | 91 |
| A10 | 14 | 19 | 14 | 14 | 13 | 8 | 7 | 5 | 94 |
| A11 | 14 | 19 | 13 | 14 | 14 | 8 | 7 | 5 | 94 |
| A12 | 14 | 19 | 14 | 13 | 14 | 8 | 6 | 5 | 93 |
| A13 | 14 | 19 | 14 | 14 | 13 | 8 | 6 | 5 | 93 |
| A14 | 14 | 19 | 14 | 13 | 13 | 8 | 6 | 5 | 92 |

## Minor improvements

A06 p. 10, A09 p. 11 and A13 p. 11 end with short follow-up checks. Some field-reference rows use generic source-check wording, and infrequent variants have fewer worked examples. These reduce layout and training-depth scores. They do not introduce an incorrect live release route.

## Accepted file hashes

| Volume | Source directory | Filename | Pages | PDF SHA256 | DOCX SHA256 |
|---|---|---|---:|---|---|
| D05 | accounts-live-final-replacements | Department-D05-Finance-and-Accounts-v1.1.pdf | 18 | `653aeaec5364412b0f7df004b1034fff284a02c6c99e8a6827c2cfa21904a513` | `52df13ae4d6309dbd316c29cac084828fd60c56e6d061457383e7385d4eddf87` |
| A01 | accounts-live-final-replacements | Manual-A01-Purchase-Invoice-v1.0.pdf | 10 | `c077fe1aa1dcbd542f86c372e1910a00f4ac01ee232ceb6c966f7ee2db85b586` | `f2e8f16db23b73059fc19e93b255dc3b0ea400fb17eef1e6f43e98675c0a2b2d` |
| A02 | accounts-live-review | Manual-A02-Sales-Invoice-v1.0.pdf | 9 | `76331f54bdb4a8b89bf3e6de5faff1dde2d76185ff5c3b6d99f45f0a89a9a350` | `d68bef4469920df5874d93460fb5d06f1935e1441af6e2bfc9f73010eee2fba9` |
| A03 | accounts-live-final-replacements | Manual-A03-Payment-Entry-v1.0.pdf | 10 | `dfbd4758f2096c57ca0e308f2b42d0dde1210bb4b377ca679f039c265e10e61a` | `e5f360e6edb3d5bf9b3dd83ee452191bd1e0dbbc4d350fbb0464baa5c40f87d7` |
| A04 | accounts-live-review | Manual-A04-Journal-Entry-v1.0.pdf | 7 | `18ae2fd98898deaefc509966f541e3197ebb6d973b15231a625762d576930a01` | `6830ab9a9e056f216906235c6a979761bdc592b10803d1792f92a4e4f3e35731` |
| A05 | accounts-live-review | Manual-A05-Banking-v1.0.pdf | 26 | `ab747f1c57779be5c286f3feee1592dead189d54339810134006982332f9a65f` | `fbf048d70439f36cdbfe57e7c701063acba63e2c8c25653d36678fcfbd5fd0fb` |
| A06 | accounts-live-review | Manual-A06-Payment-Reconciliation-v1.0.pdf | 10 | `b7df0c62a44a05ab20a5fab2814cc43f37c576bd66c5d31c74280679be273c77` | `9fbcfd59e7cc6e85963682a8c2adaf18062bebd8405ad326518c72c009c10018` |
| A07 | accounts-live-review | Manual-A07-Accounting-Reports-v1.0.pdf | 46 | `ee910dbf524205237ea8dd372ebff742f1d554bb37897420e17564fb2e3eb29c` | `53a48f839c0d7a066c143468cb02c8e9a25453292a822028de8d6ad78f0b9e22` |
| A08 | accounts-live-review | Manual-A08-Tax-Configuration-v1.0.pdf | 22 | `f73633d389ee37d60e2ffdef05f359a9df2dd770c18938c9f87f0671435fc461` | `0f04e953aa23d1e4a7fba10d7fdec343a378f35524944a004b31702f3c7544c9` |
| A09 | accounts-live-review | Manual-A09-Budgeting-v1.0.pdf | 11 | `7943cf2372cca363b661b2dff58b8ec3078a55e8f3ae493b9cd83b4699b11fce` | `a060e1d85073d34e5a1872fa0af777043aac258b324faae855de5d59274c7861` |
| A10 | accounts-live-review | Manual-A10-Opening-Closing-and-Foreign-Currency-v1.0.pdf | 17 | `e153d80f3ddf6143914322c73e12b89bfb7a6c256629d5473fb7a9a3c23c8243` | `0dbcad99b86aea5016029c2a317f0e70b8299ccb24fc5a901e19c3cd42301de6` |
| A11 | accounts-live-review | Manual-A11-Accounting-Masters-v1.0.pdf | 26 | `da644a5583c843d0b046351b0a8925ee9ffd1edba5ebeb536a4605154a296a9c` | `db24e5239612fb57afe229ba12731d86d9de34600c041668370bd70491a68317` |
| A12 | accounts-live-review | Manual-A12-Collections-and-Recurring-Billing-v1.0.pdf | 19 | `7e35401f88b1c90afbaaa30072cddfa225ea6ff984071d1c42afa5bf00a1ee74` | `df7e24eb5324e7c30861c8b605ca1327242a599c76a65b2174f29519dada6149` |
| A13 | accounts-live-review | Manual-A13-Ledger-Maintenance-v1.0.pdf | 11 | `e4b88cdfd9e4ad7dddfcef981d070e06139aaa38fa62962d30832983df98f04b` | `b8135c285c570d61f334bdac17fb346179fe362ff0231d4fa132947767ce6f63` |
| A14 | accounts-live-review | Manual-A14-Share-Records-v1.0.pdf | 12 | `d143f74aea9d4b1d33f00fa8316a515356850d7f57c91c2667e9baf21f66f14a` | `7a3be4f44c7c031ae71ba093217ed00e1bee95f22688d66f5b965f35cba7f683` |

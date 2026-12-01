# Email Dataset Findings and Stage C Proposal

Date: 1 December 2026. Status: **findings only. No model has been trained**, and no
raw emails are committed.

This document answers one question: *is there labelled email data that can honestly
train and evaluate the CP1 email-header Random Forest?* It covers the downloaded
Nazario corpus (measured locally) and newer published datasets (checked from their
primary pages).

## 1. Nazario phishing corpus: downloaded and measured

### Provenance

| Item | Value |
| --- | --- |
| Source | <https://monkey.org/~jose/phishing/> (directory index) |
| Licence | README.txt and LICENSE.txt: **CC BY 4.0** (attribution required; derivatives and commercial use allowed) |
| Downloaded | 1 December 2026, 13:28–13:29 UTC, into the Git-ignored folder `ml_model/data/external/email/nazario/` |
| Excluded on purpose | `private-phishing4.mbox`. No terms are stated for it, and the "private" prefix is unexplained. |
| Excluded: removed by Microsoft Defender | `phishing3.mbox` (server Last-Modified 2007-08-07, 20,067,215 bytes). See "Exclusion record" below. |
| Collection notes (README) | One person's inbox, so "representative", not exhaustive. Hand-classified, so it may contain errors. Earlier mailboxes are anonymised (destination IPs and domains) and later ones are not. Malware is not intended to be present. |
| Local evidence | `SHA256SUMS`, one `*.headers` file per download (server `Last-Modified`), and download start and finish times |

| File | Server Last-Modified | SHA-256 |
| --- | --- | --- |
| README.txt | 2026-02-20 | `4589b63a4149bff0b65e82c2110baaebee36e5d9219009a31cc78bb6ab597fab` |
| LICENSE.txt | 2026-02-20 | `9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411` |
| 20051114.mbox | 2014-02-10 | `928cbf1c394d01d0b398ded8dc7cbd94dd4ce9cb0d4efdecd12696338c247926` |
| phishing0.mbox | 2005-06-13 | `6184b0a34ed8cbbb252676e21c1eab9eac5fa4be89c61e30cc9954ebbb25d848` |
| phishing1.mbox | 2005-11-15 | `99f02474a11086408a5ce6d11ef38823f003c6611a4312c31fbee96773eeba28` |
| phishing2.mbox | 2006-08-07 | `5113277984eae759a5ff958ccf408b542441ce033a49b923ab3b0f324075e6bd` |
| phishing-2015 | 2018-05-15 | `7523e62a5e6e4ee8134ab8b1a628e423097a7779e1003b28422864aa34f1c319` |
| phishing-2016 | 2018-05-15 | `42393e4d686193bfb879d1608c23fd4d3b698ccd4d73f0e1d2276ba709718483` |
| phishing-2017 | 2018-05-15 | `110fba876b38b44035bf065788952674bc68a7b6879c345a515a9ac844b1d704` |
| phishing-2018 | 2019-01-11 | `83f49cf2a76c7b29b205d22d8778e46848e36af0f15ee1df126a543696acd48d` |
| phishing-2019 | 2020-01-03 | `cab39d6fcb38cf80cdaabb3e6ffd1222777e2fcaac7e8480321b7f729c2e3c0e` |
| phishing-2020 | 2021-03-08 | `99e20bf25f5e8556d37103f2c8140cd75181a62d3df91df8acf9d9aece9f08bb` |
| phishing-2021 | 2022-02-12 | `636707cff42245d1482e4ae8a2c03369717a5e06bf9d1a0f4ec5dcd846661cee` |
| phishing-2022 | 2023-01-31 | `a6291e2cb990204766fce425423949b403cce4ae6a660fc8d08812e40a063fa7` |
| phishing-2023 | 2024-01-01 | `5007f1c1dc91b15e93e988afa3a1cf402e15c88f765d3057be8bfec50dae1fe8` |
| phishing-2024 | 2025-01-05 | `60afa40a2757170093a2bde31ec9cda4e54d33992203ce04bfbbc86d2e5e5b99` |
| phishing-2025 | 2026-02-19 | `f1fa7e0fe35c9a16f36d9aa20ade7e1d3908d1d0c1d917b8c53c8aa799ec1c8f` |

### Exclusion record: `phishing3.mbox`

| Observation (1 December 2026) | Evidence |
| --- | --- |
| The first download (21:28 local time) completed with HTTP 200, but the file was missing from disk afterwards. | curl response headers saved. A directory listing taken afterwards showed no file. |
| The second download (21:29) completed, and the file was present at 20,067,215 bytes. | Directory listing |
| A read for hashing failed with "Permission denied". | `sha256sum` error |
| Later, the file no longer existed. | `Get-Item` returned "path does not exist". |
| Microsoft Defender detection history (`Get-MpThreatDetection`) lists three detections of this exact path, at 21:28:42, 21:29:41 and 21:29:50, each with `ActionSuccess: True`. | Read-only PowerShell query |
| The threat ID resolves (`Get-MpThreat`) to `PWS:HTML/Bankfraud` (severity 5), which is now inactive. | Read-only PowerShell query |

**Conclusion.** Defender detected the file as an HTML banking-fraud (password-stealing)
page and took a successful action on it. Defender's detection record does not say
whether that action was quarantine or deletion, so this document does not claim
either.

- The file was never hashed or parsed, and is not part of any analysis.
- No antivirus setting was changed and no exclusion was added.
- It stays excluded.

### Measured header availability

These are aggregate counts from Python's `mailbox` parser. No message content was
printed or stored.

| File | Messages | Date-header years | Reply-To | Received | Auth-Results | ARC | DKIM-Sig |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20051114.mbox | 438 | 1970–2005* | 50.5% | 100% | 0% | 0% | 0% |
| phishing0.mbox | 414 | 1970–2005* | 46.6% | 100% | 0% | 0% | 0% |
| phishing1.mbox | 456 | 1970–2005* | 48.9% | 99.8% | 0% | 0% | 0% |
| phishing2.mbox | 1,423 | 2002–2038* | 58.3% | 100% | 0% | 0% | 0% |
| phishing-2015 | 307 | 2015–2017 | 28.7% | 99.7% | 98.7% | 0% | 12.4% |
| phishing-2016 | 494 | 2016–2017 | 16.6% | 99.8% | 28.5% | 0% | 8.3% |
| phishing-2017 | 325 | 2016–2018 | 19.7% | 99.4% | 8.3% | 0% | 12.9% |
| phishing-2018 | 288 | 2017–2019 | 13.2% | 99.7% | 5.9% | 0% | 18.8% |
| phishing-2019 | 243 | 2018–2019 | 9.5% | 99.6% | 3.7% | 0% | 33.7% |
| phishing-2020 | 158 | 2020–2021 | 11.4% | 99.4% | 5.1% | 1.9% | 51.3% |
| phishing-2021 | 101 | 2021–2022 | 10.9% | 99.0% | 69.3% | 3.0% | 48.5% |
| phishing-2022 | 247 | 2022 | 6.9% | 99.2% | 99.2% | 72.1% | 68.4% |
| phishing-2023 | 419 | 2022–2023 | 16.7% | 100% | 100% | 99.5% | 61.8% |
| phishing-2024 | 403 | 2024–2030* | 23.1% | 99.8% | 99.8% | 98.5% | 73.0% |
| phishing-2025 | 481 | 2024–2025 | 23.7% | 100% | 100% | 98.8% | 83.4% |
| **Total** | **6,197** | | | | | | |

\* Some `Date` headers are implausible (1970, 2030, 2038). The Date header cannot be
trusted for splitting the data.

**What the measurements show**

- **Authentication headers record the mailbox's setup, not phishing.**
  - `Authentication-Results` is absent before 2015.
  - It swings between 4% and 99% across 2015–2021, and is about 100% from 2022.
  - `ARC` appears only from 2022.
  - These swings match changes in the receiving server's configuration over time. A
    model given these features would learn *which year and which inbox*.
- **The recipient is a shortcut.** The most common `To` domain is the corpus owner's
  own domain in every file from 2005-11 onwards. Older files use anonymised
  placeholders (`domain.com`, `example.com`). Recipient fields must be dropped.
- **Duplicates are common.**
  - 1,914 messages fall into 712 groups that share an identical decoded text body.
  - 367 Message-IDs occur more than once (the 2005 files overlap).
  - Near-duplicate campaigns (the same lure with small edits) are not yet counted.
- **Phishing only.** There is no legitimate class, so Nazario alone cannot train a
  classifier.

## 2. Newer published datasets: checked from primary pages

| Dataset | Licence / access | Classes | Dates | Format and header fields | Suitable for CP1 header features? |
| --- | --- | --- | --- | --- | --- |
| [Phishing Email Curated Datasets (Champa et al.), Zenodo 8339691](https://zenodo.org/records/8339691) | **CC BY 4.0**, open | Not described on the record | 1995–2022 overall | 11 CSV files (CEAS_08, Enron, Ling, Nazario, Nazario_5, Nigerian_5, Nigerian_Fraud, SpamAssasin, TREC_05/06/07). Columns are not shown on the record. These are re-packaged versions of the older corpora. | **Unconfirmed, probably no.** These are CSV extractions, not raw messages, so Received and authentication headers are unlikely. The legitimate rows come from the same old corpora (Enron, TREC, SpamAssassin). Column names need checking (about 8 MB download for Nazario.csv). |
| [MeAJOR corpus (arXiv 2507.17978)](https://arxiv.org/abs/2507.17978) | No dataset licence or download location found in the readable text. CC BY 4.0 covers the paper. | 0 benign / 1 phishing | Not stated | 20 derived features: sender/receiver (hashed or masked), date, subject, body, URL statistics, attachment counts. **No Reply-To, Return-Path, Received or authentication headers.** | **No.** Built from Nazario, Nigerian Fraud and TREC-05/06/07, so the same era confounding applies. |
| [EPVME (GitHub)](https://github.com/sunknighteric/EPVME-Dataset/) | GPL-3.0, "for research purpose" | **Malicious only** | Not stated | EML files with headers (Received count, Reply-To, Message-ID named). Authentication headers are not named. The README gives inconsistent counts (49,136 vs 37,283). | **No legitimate class.** Could add phishing variety, but its provenance is unclear. |
| [Avocado Research Email Collection (LDC2015T03)](https://catalog.ldc.upenn.edu/LDC2015T03) | Signed LDC licence agreements plus fees (amount behind login) | **Unlabelled** legitimate business mail | Not stated on the page (the company is defunct; the release is 2015) | XML metadata and text per item. Full headers are not confirmed. **The page warns that it contains malware.** | **Unlikely.** It costs money, needs signed agreements, is probably pre-2015, has unconfirmed headers and contains malware. |
| Enron (CMU, May 2015) | No licence stated. Privacy request. | Legitimate (in principle) | 1998–2002 | Raw files. Received and authentication headers are expected to be absent (not verified). | **No.** Era-confounded, as explained in the design document. |
| SpamAssassin public corpus | No licence. Copyright stays with the senders. | Ham / spam (not phishing) | 2002–2006 | Full headers | **No.** Old, unlicensed, and spam is not phishing. |

**Not found:** a published, clearly licensed corpus of **legitimate** emails from
roughly **2015–2025** with **full raw headers** (Received, Authentication-Results,
DKIM). This is the missing piece. Every labelled "legitimate" class we found comes
from 1998–2007 collections. Pairing them with 2015–2025 phishing would mostly teach
the model to tell the decades apart.

## 3. Stage C proposal (for decision, not started)

The honest options are ranked below. None of them trains a model before you and your
supervisor agree.

### Option C1 (recommended): a content-and-structure email model, explicitly *not* header-based

- **Data**
  - **Phishing:** Nazario 2015–2025 (CC BY 4.0).
  - **Legitimate:** the best licensed source available. The first step is to download
    and inspect the Champa CSVs (CC BY 4.0) and record their columns.
- **Features:** only those that exist in both classes and do not reveal the source
  or year:
  - link count and link-text mismatch
  - urgency phrases
  - HTML-only message
  - attachment-extension risk
  - display-name and address mismatch
- **Features excluded:** authentication, Received and recipient fields, and any
  dataset-specific header.
- **Leakage checks**
  - **Source-probe test:** a model must fail to predict the source dataset.
  - **Group splits:** keep threads and near-duplicate campaigns together.
  - **Time split:** applied on the phishing side.
  - **Final test:** frozen and used once.
- **Reporting:** accuracy, precision, recall, F1, false-positive rate and the confusion
  matrix, reported separately from the URL model.
- **Expected outcome:** if the legitimate class is still from 1998–2007, the source
  probe will probably succeed. That would prove the model is confounded, and we would
  report that instead of a headline accuracy.

### Option C2: obtain modern legitimate mail through an institution (supervisor decision)

Examples are an institutional mailbox export of non-personal mail (newsletters,
system notices) under a data agreement, or university access to a licensed corpus.
This is not donated personal email, which you ruled out. It needs supervisor and
possibly ethics approval.

### Option C3: record Stage C as not completed due to data availability

- Stage B stays as clearly labelled partial email inspection.
- The CP1 email-header Random Forest is reported as a limitation, with this
  document as evidence.
- No email metrics are reported.

In every option:

- The frozen URL model, its final test data and its 83.35% report are untouched.
- No email metric will be quoted until a protocol is fixed and a final test is run
  once.
- Synthetic fixtures are used only for software tests.

## 4. Decisions needed

1. **Choose C1, C2 or C3.** C2, and dropping header features from C1, both change
   what CP1 promised, so the **supervisor should agree**.
2. **For C1:** may I download the Champa Zenodo CSVs (CC BY 4.0, 11 files, about
   449 MB in total, or only the smaller relevant files) into the ignored data folder
   to confirm their columns, labels and dates?
3. **`phishing3.mbox`:** decided on 1 December 2026: it stays excluded (see the exclusion record). Original question: should it stay
   excluded? (Recommended. Phishing coverage for 2005–2006 already exists, and the
   time split will rely on 2015–2025.)

## 5. C1 feasibility investigation: interim results (1 December 2026)

No model has been trained.

**Columns.** These come from partial reads of all 11 Champa files.

- No file contains raw headers. Reply-To, Return-Path, Received,
  Authentication-Results and DKIM are absent everywhere.
- The maximum is `sender, receiver, date, subject, body, urls, label`.
- `Enron.csv` and `Ling.csv` have only `subject, body, label`.

**Downloaded in full, with MD5 matching Zenodo.**

- `Nazario_5.csv`: 3,065 rows (1,500 legitimate, 1,565 phishing).
- `SpamAssasin.csv`: 5,809 rows (4,091 ham, 1,718 spam). Its label 1 means
  **spam**, not phishing.

**Measured confounding in `Nazario_5.csv`**

| Measure | Legitimate (label 0) | Phishing (label 1) |
| --- | --- | --- |
| Date-header years | 1992–2008, median 2002. Exactly 300 rows each from 2001, 2002, 2007 and 2008, which looks like stratified sampling from older corpora. | 2015–2022, median 2018 |
| Most common receiver domain | blank (191), `cse.psu.edu` (142) | `monkey.org` (1,028 of 1,565; the corpus owner) |
| Quoted reply lines / mailing-list subject tags | 33.7% / 17.4% | 0.1% / 2.6% |
| Rows containing `http` | 49.6% | 12.4% |

- **The years do not overlap at all.** Any date-related signal, and probably the
  writing style, separates the classes by decade.
- The legitimate side is dominated by mailing-list and reply threads. The phishing
  side is one person's inbox.
- **Duplicates:** 78 rows in 37 exact-duplicate body groups, none with conflicting
  labels. 348 rows share their subject and sender domain with another row.
- **Not verified:** how the `_5` files were built (where the legitimate rows came
  from). Both Champa papers redirect away from their PDFs.

**Interim conclusion.** `Nazario_5` cannot support an honest phishing-vs-legitimate
evaluation as packaged, because class equals era equals collection.
`SpamAssasin.csv` is ham vs spam from 2002, which is the wrong task and the wrong era.
Any C1 model on these files would be a **content-based** model with severe
class/source confounding. It would not fulfil the CP1 email-header requirement.

**Still to do before any decision**

- a source-probe diagnostic
- thread and near-duplicate grouping
- checking the remaining Champa files for a legitimate class that overlaps
  2015–2022

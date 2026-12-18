# System overview

Practice Desk lets accounting firms onboard themselves, create one workspace per client, assign staff and client users, upload financial and legal documents, and ask questions whose answers are backed by quotes from those documents.

## Actors
| Actor | Can do |
|---|---|
| Firm owner | Everything in the firm, including managing administrators |
| Administrator | Create client workspaces, add members, assign people, review every workspace |
| Accountant | Upload, review extractions, export, retry and ask questions in assigned workspaces |
| Client user | Upload receipts and ask questions in assigned workspaces; sees cited pages but not the document list or exports |

## Main flows
1. **Onboarding**: register → create firm (caller becomes owner) → add client workspaces → add registered colleagues by email → assign them to workspaces.
2. **Ingestion**: batch upload (PDF/PNG/JPEG) → validation and SHA-256 deduplication → original stored privately → job queued in the same transaction.
3. **Processing**: worker claims the job with a lease → native text / tables / OCR / vision transcription → structured invoice fields and reconciliation warnings → chunking and embeddings → one transaction publishes pages, chunks and snapshot and bumps the workspace `index_version`.
4. **Questions**: authorised Ready chunks of the workspace → hybrid ranking → Gemini answers only from numbered passages → every quote and number is verified → cached by index version.

## Out of scope for the prototype
Email invitations, SSO, billing, external object storage, spreadsheet import, multi-region deployment.

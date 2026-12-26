-- SafePay Enterprise v1.0 — 12 Enterprise tables (SQLite WAL)
-- Coexists cleanly alongside the 6 inherited SafePay v0.2.1 tables in app/db/schema.sql.

CREATE TABLE IF NOT EXISTS organizations (
    org_id          TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    tax_id          TEXT NOT NULL UNIQUE,
    total_cash      INTEGER NOT NULL DEFAULT 5000000000 CHECK (total_cash >= 0)
);

CREATE TABLE IF NOT EXISTS departments (
    dept_id           TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    name              TEXT NOT NULL,
    budget_quarterly  INTEGER NOT NULL CHECK (budget_quarterly >= 0),
    budget_spent      INTEGER NOT NULL DEFAULT 0 CHECK (budget_spent >= 0)
);

CREATE TABLE IF NOT EXISTS employees (
    emp_id            TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    dept_id           TEXT NOT NULL REFERENCES departments(dept_id),
    full_name         TEXT NOT NULL,
    email             TEXT NOT NULL UNIQUE,
    role              TEXT NOT NULL CHECK (role IN ('REQUESTER','CHECKER','APPROVER')),
    role_tier         INTEGER NOT NULL DEFAULT 1,
    daily_approved    INTEGER NOT NULL DEFAULT 0 CHECK (daily_approved >= 0),
    pin_hash          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vendors (
    vendor_id         TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    legal_name        TEXT NOT NULL,
    tax_id            TEXT NOT NULL,
    account_number    TEXT NOT NULL,
    bank_code         TEXT NOT NULL,
    trust_level       TEXT NOT NULL DEFAULT 'NEW' CHECK (trust_level IN ('NEW','VERIFIED')),
    transfer_count    INTEGER NOT NULL DEFAULT 0,
    avg_amount        INTEGER NOT NULL DEFAULT 0,
    last_paid_at      TIMESTAMP,
    UNIQUE (org_id, tax_id)
);

CREATE TABLE IF NOT EXISTS vendor_aliases (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id         TEXT NOT NULL REFERENCES vendors(vendor_id) ON DELETE CASCADE,
    alias_raw         TEXT NOT NULL,
    alias_norm        TEXT NOT NULL,
    usage_count       INTEGER NOT NULL DEFAULT 1,
    UNIQUE (vendor_id, alias_norm)
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id             TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    dept_id           TEXT NOT NULL REFERENCES departments(dept_id),
    vendor_id         TEXT NOT NULL REFERENCES vendors(vendor_id),
    po_number         TEXT NOT NULL UNIQUE,
    po_amount         INTEGER NOT NULL CHECK (po_amount > 0),
    description       TEXT,
    status            TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','PARTIAL','CLOSED'))
);

CREATE TABLE IF NOT EXISTS expense_policies (
    policy_id         TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    category          TEXT NOT NULL,
    max_per_item      INTEGER NOT NULL CHECK (max_per_item > 0),
    auto_green_limit  INTEGER NOT NULL CHECK (auto_green_limit >= 0),
    description_vi    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id            TEXT PRIMARY KEY,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    source_format     TEXT NOT NULL CHECK (source_format IN ('IMAGE_OCR','PDF_OCR','VNPT_INVOICE_XML','VOICE_NOTE')),
    file_name         TEXT NOT NULL,
    stored_path       TEXT,
    content_sha256    TEXT NOT NULL,
    invoice_symbol    TEXT,
    invoice_no        TEXT,
    vendor_tax_id     TEXT,
    extracted_json    TEXT NOT NULL DEFAULT '{}',
    ocr_raw_text      TEXT,
    uploaded_by       TEXT NOT NULL REFERENCES employees(emp_id),
    created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payment_batches (
    batch_id          TEXT PRIMARY KEY,
    sign_intent_id    TEXT UNIQUE,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    title             TEXT NOT NULL,
    created_by        TEXT NOT NULL REFERENCES employees(emp_id),
    approved_by       TEXT REFERENCES employees(emp_id),
    total_amount      INTEGER NOT NULL DEFAULT 0,
    item_count        INTEGER NOT NULL DEFAULT 0,
    ca_signature_ref  TEXT,
    ekyc_verified     INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'PENDING_CFO' CHECK (status IN ('PENDING_CFO','SIGNED_PAID','REJECTED')),
    created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    signed_at         TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payment_requests (
    req_id              TEXT PRIMARY KEY,
    intent_id           TEXT NOT NULL UNIQUE,
    org_id              TEXT NOT NULL REFERENCES organizations(org_id),
    dept_id             TEXT NOT NULL REFERENCES departments(dept_id),
    requester_id        TEXT NOT NULL REFERENCES employees(emp_id),
    batch_id            TEXT REFERENCES payment_batches(batch_id),
    doc_id              TEXT REFERENCES documents(doc_id),
    po_id               TEXT REFERENCES purchase_orders(po_id),
    vendor_id           TEXT REFERENCES vendors(vendor_id),
    req_type            TEXT NOT NULL CHECK (req_type IN ('EXPENSE_REIMB','VENDOR_AP','ADVANCE')),
    category            TEXT NOT NULL,
    recipient_name      TEXT NOT NULL,
    recipient_account   TEXT NOT NULL,
    bank_code           TEXT NOT NULL,
    amount_requested    INTEGER NOT NULL CHECK (amount_requested > 0),
    amount_eligible     INTEGER NOT NULL CHECK (amount_eligible >= 0),
    policy_overage      INTEGER NOT NULL DEFAULT 0 CHECK (policy_overage >= 0),
    invoice_date        TEXT,
    invoice_number      TEXT,
    privacy_trace_id    TEXT,
    note                TEXT DEFAULT '',
    source_type         TEXT NOT NULL CHECK (source_type IN ('CHAT','VOICE','OCR_IMAGE','OCR_PDF','XML_INVOICE')),
    suggested_alias     TEXT,
    lane                TEXT NOT NULL CHECK (lane IN ('GREEN','AMBER','RED')),
    decision            TEXT NOT NULL CHECK (decision IN ('GREEN_FAST_TRACK','AMBER_CLARIFY','AMBER_ENHANCED_VERIFY','RED_RISK_XRAY')),
    risk_score          REAL NOT NULL DEFAULT 0.0 CHECK (risk_score BETWEEN 0.0 AND 1.0),
    reasons_vi          TEXT NOT NULL DEFAULT '[]',
    evidence_highlights TEXT NOT NULL DEFAULT '[]',
    ekyc_required       INTEGER NOT NULL DEFAULT 0,
    status              TEXT NOT NULL DEFAULT 'SUBMITTED'
                        CHECK (status IN ('DRAFT','SUBMITTED','CHECKER_VERIFIED','IN_BATCH','APPROVED_PAID','CLARIFY_NEEDED','BLOCKED','REJECTED')),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NOT (source_type IN ('OCR_IMAGE','OCR_PDF','XML_INVOICE') AND suggested_alias IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    entry_id          TEXT PRIMARY KEY,
    req_id            TEXT NOT NULL REFERENCES payment_requests(req_id),
    batch_id          TEXT REFERENCES payment_batches(batch_id),
    dept_id           TEXT NOT NULL REFERENCES departments(dept_id),
    debit_account     TEXT NOT NULL,
    credit_account    TEXT NOT NULL,
    amount            INTEGER NOT NULL CHECK (amount > 0),
    note              TEXT,
    posted_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id            TEXT NOT NULL REFERENCES organizations(org_id),
    actor_id          TEXT NOT NULL,
    actor_role        TEXT NOT NULL,
    action            TEXT NOT NULL,
    entity_type       TEXT NOT NULL,
    entity_id         TEXT NOT NULL,
    diff_json         TEXT NOT NULL DEFAULT '{}',
    prev_hash         TEXT NOT NULL,
    entry_hash        TEXT NOT NULL,
    created_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_sha256 ON documents(org_id, content_sha256);
CREATE INDEX IF NOT EXISTS idx_documents_invoice_key ON documents(org_id, vendor_tax_id, invoice_symbol, invoice_no);
CREATE INDEX IF NOT EXISTS idx_requests_lane_status ON payment_requests(lane, status);
CREATE INDEX IF NOT EXISTS idx_requests_batch ON payment_requests(batch_id);
CREATE INDEX IF NOT EXISTS idx_audit_org_log ON audit_logs(org_id, log_id);

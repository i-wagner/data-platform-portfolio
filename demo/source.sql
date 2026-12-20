CREATE TABLE folders (
    id text PRIMARY KEY,
    name text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE users (
    id text PRIMARY KEY,
    email text NOT NULL,
    status text NOT NULL,
    password_digest text,
    otp_secret text
);

CREATE TABLE roles (
    id text PRIMARY KEY,
    name text NOT NULL
);

CREATE TABLE user_roles (
    user_id text NOT NULL,
    role_id text NOT NULL
);

CREATE TABLE permissions (
    id text PRIMARY KEY,
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    grantee_type text NOT NULL,
    grantee_id text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE surveys (
    id text PRIMARY KEY,
    folder_id text NOT NULL,
    name text NOT NULL,
    description text,
    countries text[] NOT NULL,
    clients text[] NOT NULL,
    status text NOT NULL,
    data jsonb NOT NULL,
    metrics jsonb NOT NULL,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL
);

CREATE TABLE results (
    id text PRIMARY KEY,
    qrid text,
    survey_id text NOT NULL,
    external_survey_id text,
    external_supplier_id text,
    external_response_id text,
    external_respondent_id text,
    status text NOT NULL,
    data jsonb NOT NULL,
    metrics jsonb NOT NULL,
    metadata jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE answers (
    id text NOT NULL,
    result_id text NOT NULL,
    survey_id text NOT NULL,
    answer_group text NOT NULL,
    column_key text NOT NULL,
    value text,
    value_locales jsonb,
    position integer NOT NULL,
    serializer_version integer,
    processed_at timestamptz,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

INSERT INTO folders VALUES
    ('folder-demo', 'Example folder', now(), now());

INSERT INTO users (id, email, status, password_digest, otp_secret) VALUES
    ('user-demo', 'demo@example.test', 'active', 'synthetic-only', 'synthetic-only');

INSERT INTO roles VALUES ('role-demo', 'Example analyst');
INSERT INTO user_roles VALUES ('user-demo', 'role-demo');
INSERT INTO permissions VALUES
    ('permission-demo', 'folder', 'folder-demo', 'role', 'role-demo', now(), now());

INSERT INTO surveys (
    id, folder_id, name, description, countries, clients, status, data, metrics,
    deleted_at, created_at
) VALUES (
    'survey-demo', 'folder-demo', 'Example survey', 'Synthetic demonstration data',
    ARRAY['GB', 'US'], ARRAY['example'], 'active',
    '{"pages":[{"elements":[{"type":"text","name":"q1"},{"type":"matrix","name":"q2","rows":["row_a","row_b"]}]}]}',
    '{}', NULL, now()
);

INSERT INTO results (
    id, qrid, survey_id, status, data, metrics, metadata, created_at, updated_at
) VALUES (
    'result-demo', 'response-demo', 'survey-demo', 'complete',
    '{"q1":"yes","q2":"row_a"}', '{}', '{}', now(), now()
);

INSERT INTO answers (
    id, result_id, survey_id, answer_group, column_key, value, value_locales,
    position, serializer_version, processed_at, created_at, updated_at
) VALUES
    ('answer-demo-1', 'result-demo', 'survey-demo', 'respondent', 'q1', 'yes',
     '{"en":"Yes"}', 1, 1, now(), now(), now()),
    ('answer-demo-2', 'result-demo', 'survey-demo', 'respondent', 'q2', 'row_a',
     '{"en":"First row"}', 2, 1, now(), now(), now());

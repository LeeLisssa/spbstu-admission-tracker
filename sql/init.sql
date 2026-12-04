CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sources (
    id BIGSERIAL PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('calendar', 'list'))
);

CREATE TABLE subscriptions (
    user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    source_id BIGINT NOT NULL REFERENCES sources (id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, source_id)
);

CREATE TABLE snapshots (
    id BIGSERIAL PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES sources (id) ON DELETE CASCADE,
    content_hash TEXT NOT NULL,
    summary TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX snapshots_source_fetched_idx ON snapshots (source_id, fetched_at DESC, id DESC);

CREATE TABLE places (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    direction_code TEXT NOT NULL,
    applicant_code TEXT NOT NULL,
    basis TEXT NOT NULL,
    place TEXT,
    score TEXT,
    status TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, direction_code, applicant_code, basis)
);

INSERT INTO sources (code, title, url, kind) VALUES
    (
        'bachelor-deadlines',
        'Сроки приёма, бакалавриат и специалитет',
        'https://www.spbstu.ru/abit/bachelor/oznakomitsya-with-the-regulations/plan-the-calendar-of-admission-to-the-1st-year/',
        'calendar'
    ),
    (
        'master-deadlines',
        'Сроки приёма, магистратура',
        'https://www.spbstu.ru/abit/master/review-the-regulatory-documents/plan-the-calendar-of-admission/',
        'calendar'
    );

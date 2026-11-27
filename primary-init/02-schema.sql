-- InternStudent дерекқор сұлбасы
CREATE TABLE users (
    id            BIGSERIAL PRIMARY KEY,
    email         VARCHAR(160) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name     VARCHAR(120) NOT NULL,
    role          VARCHAR(16) NOT NULL DEFAULT 'user'
                  CHECK (role IN ('user', 'employer', 'admin')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    phone         VARCHAR(40),
    university    VARCHAR(160),
    skills        VARCHAR(500),
    about         TEXT,
    company_name  VARCHAR(160)
);

-- products = вакансиялар / тәжірибе орындары
CREATE TABLE products (
    id           BIGSERIAL PRIMARY KEY,
    slug         VARCHAR(140) UNIQUE NOT NULL,
    name         VARCHAR(140) NOT NULL,
    summary      VARCHAR(300) NOT NULL,
    description  TEXT NOT NULL,
    price        NUMERIC(12,2),
    image_url    TEXT,
    is_active    BOOLEAN NOT NULL DEFAULT true,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    owner_id     BIGINT REFERENCES users(id) ON DELETE CASCADE,
    company_name VARCHAR(160) NOT NULL,
    city         VARCHAR(80) NOT NULL,
    work_format  VARCHAR(12) NOT NULL CHECK (work_format IN ('office', 'remote', 'hybrid')),
    category     VARCHAR(20) NOT NULL,
    features     TEXT NOT NULL,
    audience     VARCHAR(300) NOT NULL,
    contact      VARCHAR(200) NOT NULL,
    moderation   VARCHAR(12) NOT NULL DEFAULT 'pending'
                 CHECK (moderation IN ('pending', 'approved', 'rejected'))
);

CREATE TABLE survey_responses (
    id         BIGSERIAL PRIMARY KEY,
    user_id    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    rating     SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    intent     VARCHAR(40) NOT NULL,
    comment    TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE offices (
    id        BIGSERIAL PRIMARY KEY,
    name      VARCHAR(120) NOT NULL,
    address   VARCHAR(240) NOT NULL,
    latitude  NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    phone     VARCHAR(40),
    email     VARCHAR(160)
);

CREATE TABLE applications (
    id           BIGSERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id   BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    cover_letter TEXT NOT NULL,
    status       VARCHAR(12) NOT NULL DEFAULT 'new'
                 CHECK (status IN ('new', 'review', 'accepted', 'rejected')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, product_id)
);

CREATE TABLE feedback (
    id         BIGSERIAL PRIMARY KEY,
    name       VARCHAR(120) NOT NULL,
    contact    VARCHAR(160) NOT NULL,
    message    TEXT NOT NULL,
    is_done    BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 13-лаба: жоба паспорты (бір ғана жол)
CREATE TABLE project_profile (
    id               SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    project_name     VARCHAR(200) NOT NULL,
    problem_solution TEXT NOT NULL,
    target_audience  TEXT NOT NULL,
    market_analysis  TEXT NOT NULL,
    competitors      TEXT NOT NULL,
    mvp_conclusion   TEXT NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX products_public_idx ON products (is_active, moderation, created_at DESC);
CREATE INDEX applications_product_idx ON applications (product_id);

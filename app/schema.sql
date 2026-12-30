CREATE TABLE IF NOT EXISTS lecturers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- never used twice: an old cookie must not open a new account
    name TEXT NOT NULL,
    login TEXT NOT NULL UNIQUE,          -- e-mail, lower case
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- never used twice: an old cookie must not open a new account
    name TEXT NOT NULL,
    login TEXT NOT NULL UNIQUE,          -- university e-mail, lower case
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    who TEXT NOT NULL,                   -- role, login and network address
    at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS login_failures_who ON login_failures (who, at);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    lecturer_id INTEGER NOT NULL REFERENCES lecturers (id),
    name TEXT NOT NULL,
    check_location INTEGER NOT NULL DEFAULT 0,
    lat REAL,                            -- position of the room, not of a person
    lon REAL
);
-- Students of a course, known by their e-mail: they can be on the list before they have an account.
CREATE TABLE IF NOT EXISTS enrolments (
    course_id INTEGER NOT NULL REFERENCES courses (id),
    email TEXT NOT NULL,
    name TEXT NOT NULL,
    listed INTEGER NOT NULL,             -- 1 = from the list imported by the lecturer
    PRIMARY KEY (course_id, email)
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses (id),
    secret TEXT NOT NULL,                -- key of the animated code
    opened_at REAL NOT NULL,
    closed_at REAL,
    lat REAL,                            -- copied from the course; empty = location not checked
    lon REAL,
    heads INTEGER,                       -- people counted on the class photo; kept if the photo is deleted
    heads_found INTEGER,                 -- how many of them the detection found, before the lecturer's corrections
    heads_at REAL
);
-- At most one class photo per session, for the lecturer of the course only.
CREATE TABLE IF NOT EXISTS photos (
    session_id INTEGER PRIMARY KEY REFERENCES sessions (id),
    jpeg BLOB NOT NULL,
    frames TEXT NOT NULL                 -- JSON: [x, y, width, height, 1 if added by the lecturer], fractions of the picture
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_session ON sessions (course_id) WHERE closed_at IS NULL;
-- One line per student and session. A student's position is never stored, only a rounded distance.
CREATE TABLE IF NOT EXISTS check_ins (
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    email TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('present', 'review', 'refused')),
    reason TEXT NOT NULL,                -- ok | far | vague | no_position | denied | not_listed | same_phone | lecturer
    at REAL NOT NULL,
    distance_m INTEGER,
    device TEXT,                         -- random number kept by the browser
    outside_at REAL,                     -- last scan from outside the zone, kept if the student comes later
    outside_m INTEGER,
    PRIMARY KEY (session_id, email)
);
-- Several students of one class ask for the current question every few seconds.
CREATE INDEX IF NOT EXISTS check_ins_email ON check_ins (email);
CREATE TABLE IF NOT EXISTS polls (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    question TEXT NOT NULL,
    options TEXT NOT NULL,               -- JSON list of texts
    opened_at REAL NOT NULL,
    closed_at REAL,
    counts TEXT                          -- JSON list, written when the poll ends
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_poll ON polls (session_id) WHERE closed_at IS NULL;
-- Who answered what, only while the poll is open: ending it keeps the counts and erases these lines.
CREATE TABLE IF NOT EXISTS votes (
    poll_id INTEGER NOT NULL REFERENCES polls (id),
    email TEXT NOT NULL,
    choice INTEGER NOT NULL,
    PRIMARY KEY (poll_id, email)
);
-- Remarks sent to the lecturer during a session. The e-mail only limits how often one student writes; it is erased when the session ends.
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    text TEXT NOT NULL,
    at REAL NOT NULL,
    email TEXT,
    answered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS comments_session ON comments (session_id);

-- Summary of a class. The files it was written from are never stored.
CREATE TABLE IF NOT EXISTS summaries (
    session_id INTEGER PRIMARY KEY REFERENCES sessions (id),
    state TEXT NOT NULL CHECK (state IN ('writing', 'draft', 'published')),
    text TEXT NOT NULL DEFAULT '',       -- Markdown
    problem TEXT NOT NULL DEFAULT '',    -- why the AI wrote nothing, shown to the lecturer
    changed_at REAL NOT NULL
);
-- Requests to the AI in the last 24 hours: they cost money, so each lecturer has a daily limit.
CREATE TABLE IF NOT EXISTS summary_uses (
    lecturer_id INTEGER NOT NULL REFERENCES lecturers (id),
    at REAL NOT NULL
);

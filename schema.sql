-- SIPROYEK schema (SQLite, 3NF). Pola query dulu: lihat docs/03-ARSITEKTUR-DATABASE.md
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','manajer','anggota','viewer')),
  is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  client_name TEXT NOT NULL DEFAULT '',
  manager_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'PERENCANAAN'
    CHECK(status IN ('PERENCANAAN','AKTIF','PAUSE','SELESAI','BATAL')),
  start_date TEXT NOT NULL, due_date TEXT NOT NULL,
  budget INTEGER NOT NULL DEFAULT 0 CHECK(budget>=0),
  hourly_rate INTEGER NOT NULL DEFAULT 0 CHECK(hourly_rate>=0),
  description TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  completed_at TEXT, CHECK(due_date>=start_date));
CREATE TABLE IF NOT EXISTS project_members(
  project_id INTEGER NOT NULL REFERENCES projects(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  role_in_project TEXT NOT NULL DEFAULT 'Anggota',
  PRIMARY KEY(project_id,user_id));
CREATE TABLE IF NOT EXISTS milestones(
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
  title TEXT NOT NULL, due_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'TERBUKA' CHECK(status IN ('TERBUKA','SELESAI')));
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
  milestone_id INTEGER REFERENCES milestones(id),
  title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  assignee_id INTEGER REFERENCES users(id),
  priority TEXT NOT NULL DEFAULT 'SEDANG' CHECK(priority IN ('RENDAH','SEDANG','TINGGI','KRITIS')),
  status TEXT NOT NULL DEFAULT 'BACKLOG'
    CHECK(status IN ('BACKLOG','BERJALAN','REVIEW','SELESAI')),
  estimate_hours REAL NOT NULL DEFAULT 0 CHECK(estimate_hours>=0),
  due_date TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  completed_at TEXT);
CREATE TABLE IF NOT EXISTS task_dependencies(
  task_id INTEGER NOT NULL REFERENCES tasks(id),
  depends_on_id INTEGER NOT NULL REFERENCES tasks(id),
  PRIMARY KEY(task_id,depends_on_id), CHECK(task_id<>depends_on_id));
CREATE TABLE IF NOT EXISTS time_logs(
  id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  hours REAL NOT NULL CHECK(hours>0 AND hours<=24),
  note TEXT NOT NULL DEFAULT '', logged_date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comments(
  id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id),
  user_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
  entity TEXT NOT NULL, entity_id INTEGER, detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
-- Index hanya untuk kolom WHERE/JOIN/ORDER BY nyata
CREATE INDEX IF NOT EXISTS idx_projects_status_due ON projects(status,due_date);
CREATE INDEX IF NOT EXISTS idx_projects_manager ON projects(manager_id);
CREATE INDEX IF NOT EXISTS idx_members_user ON project_members(user_id);
CREATE INDEX IF NOT EXISTS idx_milestones_project ON milestones(project_id,due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_project_status ON tasks(project_id,status);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee_status ON tasks(assignee_id,status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_status ON tasks(due_date,status);
CREATE INDEX IF NOT EXISTS idx_tasks_milestone ON tasks(milestone_id);
CREATE INDEX IF NOT EXISTS idx_deps_task ON task_dependencies(task_id);
CREATE INDEX IF NOT EXISTS idx_timelogs_task ON time_logs(task_id);
CREATE INDEX IF NOT EXISTS idx_timelogs_user_date ON time_logs(user_id,logged_date);
CREATE INDEX IF NOT EXISTS idx_comments_task ON comments(task_id,created_at);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);

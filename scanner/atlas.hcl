env "dev" {
  schema {
    src = "file://src/schema.sql"
  }
  url = "sqlite://scans.db"
  dev = "sqlite://dev?mode=memory"
}

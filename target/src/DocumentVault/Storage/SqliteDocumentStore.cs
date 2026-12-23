using System.Globalization;
using DocumentVault.Access;
using DocumentVault.Documents;
using Microsoft.Data.Sqlite;

namespace DocumentVault.Storage;

/// <summary>SQLite storage. Every query uses parameters; no string-built SQL.</summary>
public sealed class SqliteDocumentStore(string connectionString) : IDocumentStore
{
    public void Initialize()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS versions (
                document_id TEXT NOT NULL REFERENCES documents(id),
                number INTEGER NOT NULL,
                content TEXT NOT NULL,
                author_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (document_id, number));
            CREATE TABLE IF NOT EXISTS grants (
                document_id TEXT NOT NULL REFERENCES documents(id),
                user_id TEXT NOT NULL,
                permission INTEGER NOT NULL,
                granted_at TEXT NOT NULL,
                PRIMARY KEY (document_id, user_id));
            """;
        command.ExecuteNonQuery();
    }

    public void AddDocument(Document document, DocumentVersion firstVersion)
    {
        ArgumentNullException.ThrowIfNull(document);
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        Execute(
            connection,
            "INSERT INTO documents (id, title, owner_id, created_at) VALUES ($id, $title, $owner, $at)",
            ("$id", document.Id.ToString()),
            ("$title", document.Title),
            ("$owner", document.OwnerId),
            ("$at", Format(document.CreatedAt)));
        InsertVersion(connection, firstVersion);
        transaction.Commit();
    }

    public Document? FindDocument(Guid id) =>
        QueryDocuments("SELECT id, title, owner_id, created_at FROM documents WHERE id = $id", ("$id", id.ToString()))
            .FirstOrDefault();

    public IReadOnlyList<Document> ListDocuments() =>
        QueryDocuments("SELECT id, title, owner_id, created_at FROM documents ORDER BY created_at, id");

    public IReadOnlyList<DocumentVersion> ListVersions(Guid documentId)
    {
        using var connection = Open();
        using var command = Command(
            connection,
            "SELECT document_id, number, content, author_id, created_at FROM versions WHERE document_id = $id ORDER BY number",
            ("$id", documentId.ToString()));
        using var reader = command.ExecuteReader();
        var versions = new List<DocumentVersion>();
        while (reader.Read())
        {
            versions.Add(new DocumentVersion(
                Guid.Parse(reader.GetString(0)),
                reader.GetInt32(1),
                reader.GetString(2),
                reader.GetString(3),
                Parse(reader.GetString(4))));
        }

        return versions;
    }

    public void AddVersion(DocumentVersion version)
    {
        using var connection = Open();
        InsertVersion(connection, version);
    }

    public IReadOnlyList<Grant> ListGrants(Guid documentId)
    {
        using var connection = Open();
        using var command = Command(
            connection,
            "SELECT document_id, user_id, permission, granted_at FROM grants WHERE document_id = $id ORDER BY user_id",
            ("$id", documentId.ToString()));
        using var reader = command.ExecuteReader();
        var grants = new List<Grant>();
        while (reader.Read())
        {
            grants.Add(new Grant(
                Guid.Parse(reader.GetString(0)),
                reader.GetString(1),
                (AccessLevel)reader.GetInt32(2),
                Parse(reader.GetString(3))));
        }

        return grants;
    }

    public void UpsertGrant(Grant grant)
    {
        ArgumentNullException.ThrowIfNull(grant);
        using var connection = Open();
        Execute(
            connection,
            """
            INSERT INTO grants (document_id, user_id, permission, granted_at) VALUES ($doc, $user, $perm, $at)
            ON CONFLICT (document_id, user_id) DO UPDATE SET permission = excluded.permission, granted_at = excluded.granted_at
            """,
            ("$doc", grant.DocumentId.ToString()),
            ("$user", grant.UserId),
            ("$perm", (int)grant.Level),
            ("$at", Format(grant.GrantedAt)));
    }

    public bool DeleteGrant(Guid documentId, string userId)
    {
        using var connection = Open();
        return Execute(
            connection,
            "DELETE FROM grants WHERE document_id = $doc AND user_id = $user",
            ("$doc", documentId.ToString()),
            ("$user", userId)) > 0;
    }

    private static void InsertVersion(SqliteConnection connection, DocumentVersion version)
    {
        ArgumentNullException.ThrowIfNull(version);
        Execute(
            connection,
            "INSERT INTO versions (document_id, number, content, author_id, created_at) VALUES ($doc, $n, $content, $author, $at)",
            ("$doc", version.DocumentId.ToString()),
            ("$n", version.Number),
            ("$content", version.Content),
            ("$author", version.AuthorId),
            ("$at", Format(version.CreatedAt)));
    }

    private List<Document> QueryDocuments(string sql, params (string Name, object Value)[] parameters)
    {
        using var connection = Open();
        using var command = Command(connection, sql, parameters);
        using var reader = command.ExecuteReader();
        var documents = new List<Document>();
        while (reader.Read())
        {
            documents.Add(new Document(
                Guid.Parse(reader.GetString(0)),
                reader.GetString(1),
                reader.GetString(2),
                Parse(reader.GetString(3))));
        }

        return documents;
    }

    private SqliteConnection Open()
    {
        var connection = new SqliteConnection(connectionString);
        connection.Open();
        return connection;
    }

    private static int Execute(SqliteConnection connection, string sql, params (string Name, object Value)[] parameters)
    {
        using var command = Command(connection, sql, parameters);
        return command.ExecuteNonQuery();
    }

    private static SqliteCommand Command(SqliteConnection connection, string sql, params (string Name, object Value)[] parameters)
    {
        var command = connection.CreateCommand();
        command.CommandText = sql;
        foreach (var (name, value) in parameters)
        {
            command.Parameters.AddWithValue(name, value);
        }

        return command;
    }

    private static string Format(DateTimeOffset value) => value.ToString("O", CultureInfo.InvariantCulture);

    private static DateTimeOffset Parse(string value) => DateTimeOffset.Parse(value, CultureInfo.InvariantCulture);
}

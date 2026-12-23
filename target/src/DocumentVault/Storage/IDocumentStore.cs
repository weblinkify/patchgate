using DocumentVault.Access;
using DocumentVault.Documents;

namespace DocumentVault.Storage;

/// <summary>Persistence port. The API depends on this, not on SQLite.</summary>
public interface IDocumentStore
{
    void Initialize();

    void AddDocument(Document document, DocumentVersion firstVersion);

    Document? FindDocument(Guid id);

    IReadOnlyList<Document> ListDocuments();

    IReadOnlyList<DocumentVersion> ListVersions(Guid documentId);

    void AddVersion(DocumentVersion version);

    IReadOnlyList<Grant> ListGrants(Guid documentId);

    void UpsertGrant(Grant grant);

    bool DeleteGrant(Guid documentId, string userId);
}

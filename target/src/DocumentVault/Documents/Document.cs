namespace DocumentVault.Documents;

/// <summary>Document metadata. Content lives in <see cref="DocumentVersion"/>.</summary>
public sealed record Document(Guid Id, string Title, string OwnerId, DateTimeOffset CreatedAt);

/// <summary>One immutable version of a document's content. Numbers start at 1.</summary>
public sealed record DocumentVersion(
    Guid DocumentId,
    int Number,
    string Content,
    string AuthorId,
    DateTimeOffset CreatedAt);

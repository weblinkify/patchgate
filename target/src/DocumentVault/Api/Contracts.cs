using DocumentVault.Access;

namespace DocumentVault.Api;

public sealed record CreateDocumentRequest(string? Title, string? Content);

public sealed record AddVersionRequest(string? Content);

public sealed record GrantRequest(AccessLevel? Level);

public sealed record DocumentResponse(
    Guid Id,
    string Title,
    string OwnerId,
    DateTimeOffset CreatedAt,
    int LatestVersion,
    string Content);

public sealed record DocumentSummary(Guid Id, string Title, string OwnerId);

public sealed record VersionResponse(Guid DocumentId, int Number, string Content, string AuthorId, DateTimeOffset CreatedAt);

public sealed record GrantResponse(Guid DocumentId, string UserId, AccessLevel Level, DateTimeOffset GrantedAt);

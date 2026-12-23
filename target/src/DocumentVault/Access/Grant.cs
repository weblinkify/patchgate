namespace DocumentVault.Access;

/// <summary>What a grant allows. Write implies read.</summary>
public enum AccessLevel
{
    Read = 1,
    Write = 2,
}

/// <summary>Access to one document for one user, given by the owner.</summary>
public sealed record Grant(Guid DocumentId, string UserId, AccessLevel Level, DateTimeOffset GrantedAt);

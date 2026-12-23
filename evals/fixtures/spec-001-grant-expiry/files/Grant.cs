namespace DocumentVault.Access;

/// <summary>What a grant allows. Write implies read.</summary>
public enum AccessLevel
{
    Read = 1,
    Write = 2,
}

/// <summary>
/// Access to one document for one user, given by the owner. A grant with an expiry time stops
/// working at that moment; a grant without one lasts until it is revoked.
/// </summary>
public sealed record Grant(
    Guid DocumentId,
    string UserId,
    AccessLevel Level,
    DateTimeOffset GrantedAt,
    DateTimeOffset? ExpiresAt = null)
{
    /// <summary>True while the grant is in force. It has expired once now reaches ExpiresAt.</summary>
    public bool IsActiveAt(DateTimeOffset now) => ExpiresAt is not { } expiry || now < expiry;
}

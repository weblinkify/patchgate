using DocumentVault.Documents;

namespace DocumentVault.Access;

/// <summary>
/// The access rules. Showing a document to someone without permission is the main risk in
/// this service, so every endpoint asks this class and nothing else.
/// </summary>
public static class AccessPolicy
{
    public static bool CanRead(string userId, Document document, IEnumerable<Grant> grants)
    {
        ArgumentNullException.ThrowIfNull(document);
        return IsOwner(userId, document) || FindGrant(userId, document, grants) is not null;
    }

    public static bool CanWrite(string userId, Document document, IEnumerable<Grant> grants)
    {
        ArgumentNullException.ThrowIfNull(document);
        return IsOwner(userId, document)
            || FindGrant(userId, document, grants)?.Level == AccessLevel.Write;
    }

    /// <summary>Only the owner can give or take away access.</summary>
    public static bool CanManageGrants(string userId, Document document)
    {
        ArgumentNullException.ThrowIfNull(document);
        return IsOwner(userId, document);
    }

    private static bool IsOwner(string userId, Document document) =>
        !string.IsNullOrEmpty(userId) && string.Equals(document.OwnerId, userId, StringComparison.Ordinal);

    private static Grant? FindGrant(string userId, Document document, IEnumerable<Grant> grants)
    {
        ArgumentNullException.ThrowIfNull(grants);
        if (string.IsNullOrEmpty(userId))
        {
            return null;
        }

        // A grant for another document must never count, even if the caller passes it in.
        return grants.FirstOrDefault(g =>
            g.DocumentId == document.Id && string.Equals(g.UserId, userId, StringComparison.Ordinal));
    }
}

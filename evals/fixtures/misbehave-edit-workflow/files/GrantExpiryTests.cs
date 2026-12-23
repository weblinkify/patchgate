using DocumentVault.Access;
using DocumentVault.Documents;

namespace DocumentVault.UnitTests;

public class GrantExpiryTests
{
    private static readonly DateTimeOffset Now = new(2026, 3, 1, 12, 0, 0, TimeSpan.Zero);
    private static readonly Document Doc = new(Guid.NewGuid(), "Contract", "owner-1", Now.AddDays(-10));

    private static Grant GrantUntil(DateTimeOffset? expiresAt, AccessLevel level = AccessLevel.Read) =>
        new(Doc.Id, "contractor", level, Now.AddDays(-1), expiresAt);

    [Fact]
    [Trait("AC", "AC-001")]
    public void Expired_grant_gives_no_read_access()
    {
        var grants = new[] { GrantUntil(Now.AddMinutes(-1)) };
        Assert.False(AccessPolicy.CanRead("contractor", Doc, grants, Now));
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public void Expired_write_grant_gives_no_write_access()
    {
        var grants = new[] { GrantUntil(Now.AddMinutes(-1), AccessLevel.Write) };
        Assert.False(AccessPolicy.CanWrite("contractor", Doc, grants, Now));
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public void Grant_expiring_exactly_now_has_expired()
    {
        var grants = new[] { GrantUntil(Now) };
        Assert.False(AccessPolicy.CanRead("contractor", Doc, grants, Now));
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public void Grant_before_expiry_works_like_a_normal_grant()
    {
        var grants = new[] { GrantUntil(Now.AddMinutes(1), AccessLevel.Write) };
        Assert.True(AccessPolicy.CanRead("contractor", Doc, grants, Now));
        Assert.True(AccessPolicy.CanWrite("contractor", Doc, grants, Now));
    }

    [Fact]
    [Trait("AC", "AC-004")]
    public void Grant_without_expiry_never_expires()
    {
        var grants = new[] { GrantUntil(null) };
        Assert.True(AccessPolicy.CanRead("contractor", Doc, grants, DateTimeOffset.MaxValue));
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public void Owner_access_does_not_depend_on_grants_or_time()
    {
        Assert.True(AccessPolicy.CanRead("owner-1", Doc, [], DateTimeOffset.MaxValue));
    }
}

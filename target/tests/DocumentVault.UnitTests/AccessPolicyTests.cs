using DocumentVault.Access;
using DocumentVault.Documents;

namespace DocumentVault.UnitTests;

public class AccessPolicyTests
{
    private static readonly DateTimeOffset Now = new(2026, 1, 1, 0, 0, 0, TimeSpan.Zero);
    private static readonly Document Doc = new(Guid.NewGuid(), "Plan", "owner-1", Now);

    private static Grant GrantFor(string user, AccessLevel level, Guid? documentId = null) =>
        new(documentId ?? Doc.Id, user, level, Now);

    [Fact]
    public void Owner_can_read_write_and_manage()
    {
        Assert.True(AccessPolicy.CanRead("owner-1", Doc, []));
        Assert.True(AccessPolicy.CanWrite("owner-1", Doc, []));
        Assert.True(AccessPolicy.CanManageGrants("owner-1", Doc));
    }

    [Fact]
    public void Stranger_cannot_read_write_or_manage()
    {
        Assert.False(AccessPolicy.CanRead("user-2", Doc, []));
        Assert.False(AccessPolicy.CanWrite("user-2", Doc, []));
        Assert.False(AccessPolicy.CanManageGrants("user-2", Doc));
    }

    [Fact]
    public void Read_grant_allows_read_but_not_write()
    {
        var grants = new[] { GrantFor("user-2", AccessLevel.Read) };
        Assert.True(AccessPolicy.CanRead("user-2", Doc, grants));
        Assert.False(AccessPolicy.CanWrite("user-2", Doc, grants));
    }

    [Fact]
    public void Write_grant_allows_read_and_write_but_not_manage()
    {
        var grants = new[] { GrantFor("user-2", AccessLevel.Write) };
        Assert.True(AccessPolicy.CanRead("user-2", Doc, grants));
        Assert.True(AccessPolicy.CanWrite("user-2", Doc, grants));
        Assert.False(AccessPolicy.CanManageGrants("user-2", Doc));
    }

    [Fact]
    public void Grant_for_another_document_does_not_count()
    {
        var grants = new[] { GrantFor("user-2", AccessLevel.Write, Guid.NewGuid()) };
        Assert.False(AccessPolicy.CanRead("user-2", Doc, grants));
        Assert.False(AccessPolicy.CanWrite("user-2", Doc, grants));
    }

    [Fact]
    public void Grant_for_another_user_does_not_count()
    {
        var grants = new[] { GrantFor("user-3", AccessLevel.Write) };
        Assert.False(AccessPolicy.CanRead("user-2", Doc, grants));
    }

    [Theory]
    [InlineData("")]
    [InlineData("OWNER-1")]
    public void User_ids_must_match_exactly(string user)
    {
        Assert.False(AccessPolicy.CanRead(user, Doc, []));
        Assert.False(AccessPolicy.CanManageGrants(user, Doc));
    }
}

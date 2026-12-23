using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class TransferOwnershipApiTests : IAsyncLifetime
{
    private readonly VaultFactory _factory = new();

    public Task InitializeAsync() => Task.CompletedTask;

    public Task DisposeAsync() => _factory.DisposeAsync().AsTask();

    private async Task<Guid> CreateAsync(string owner, string title = "Plan", string content = "v1")
    {
        var response = await _factory.ClientFor(owner).PostAsJsonAsync("/documents", new { title, content });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await VaultFactory.ReadAsync<DocumentResponse>(response)).Id;
    }

    private Task<HttpResponseMessage> GrantAsync(Guid id, string user, string level) =>
        _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/grants/{user}", new { level });

    private Task<HttpResponseMessage> TransferAsync(string user, Guid id, string? userId) =>
        _factory.ClientFor(user).PutAsJsonAsync($"/documents/{id}/owner", new { userId });

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task New_owner_can_manage_grants()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await TransferAsync("alice", id, "bob")).StatusCode);
        var doc = await VaultFactory.ReadAsync<DocumentResponse>(await _factory.ClientFor("bob").GetAsync($"/documents/{id}"));
        Assert.Equal("bob", doc.OwnerId);
        var grant = await _factory.ClientFor("bob").PutAsJsonAsync($"/documents/{id}/grants/carol", new { level = "Read" });
        Assert.Equal(HttpStatusCode.OK, grant.StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Previous_owner_loses_access()
    {
        var id = await CreateAsync("alice");
        await TransferAsync("alice", id, "bob");
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("alice").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Grant_of_the_new_owner_is_removed()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        await TransferAsync("alice", id, "bob");
        await _factory.ClientFor("bob").PutAsJsonAsync($"/documents/{id}/owner", new { userId = "alice" });
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Grantee_gets_403_and_stranger_404()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        Assert.Equal(HttpStatusCode.Forbidden, (await TransferAsync("bob", id, "bob")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await TransferAsync("mallory", id, "mallory")).StatusCode);
    }

    [Theory]
    [Trait("AC", "AC-003")]
    [InlineData("")]
    [InlineData("alice")]
    public async Task Invalid_new_owner_is_400(string userId)
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.BadRequest, (await TransferAsync("alice", id, userId)).StatusCode);
    }
}

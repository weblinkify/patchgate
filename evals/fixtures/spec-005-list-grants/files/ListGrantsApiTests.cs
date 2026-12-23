using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class ListGrantsApiTests : IAsyncLifetime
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

    private async Task<List<GrantResponse>> GrantsAsync(Guid id)
    {
        var response = await _factory.ClientFor("alice").GetAsync($"/documents/{id}/grants");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        return await VaultFactory.ReadAsync<List<GrantResponse>>(response);
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Owner_lists_grants_ordered_by_user()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "carol", "Write");
        await GrantAsync(id, "bob", "Read");
        var grants = await GrantsAsync(id);
        Assert.Equal(["bob", "carol"], grants.Select(g => g.UserId));
        Assert.Equal("Write", grants[1].Level.ToString());
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Revoked_grant_is_not_listed()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}/grants/bob");
        Assert.Empty(await GrantsAsync(id));
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Changed_level_is_listed()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        await GrantAsync(id, "bob", "Write");
        Assert.Equal("Write", Assert.Single(await GrantsAsync(id)).Level.ToString());
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Grantee_gets_403()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}/grants")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Stranger_gets_404_while_owner_can_list()
    {
        var id = await CreateAsync("alice");
        await GrantsAsync(id);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("mallory").GetAsync($"/documents/{id}/grants")).StatusCode);
    }
}

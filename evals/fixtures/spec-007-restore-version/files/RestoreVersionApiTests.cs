using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class RestoreVersionApiTests : IAsyncLifetime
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

    private async Task<Guid> WithTwoVersionsAsync()
    {
        var id = await CreateAsync("alice", content: "first");
        await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "second" });
        return id;
    }

    private Task<HttpResponseMessage> RestoreAsync(string user, Guid id, int n) =>
        _factory.ClientFor(user).PostAsync($"/documents/{id}/versions/{n}/restore", null);

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Restore_adds_a_new_latest_version()
    {
        var id = await WithTwoVersionsAsync();
        await GrantAsync(id, "bob", "Write");
        var response = await RestoreAsync("bob", id, 1);
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        var version = await VaultFactory.ReadAsync<VersionResponse>(response);
        Assert.Equal(3, version.Number);
        Assert.Equal("first", version.Content);
        Assert.Equal("bob", version.AuthorId);
        var doc = await VaultFactory.ReadAsync<DocumentResponse>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}"));
        Assert.Equal("first", doc.Content);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task History_is_kept()
    {
        var id = await WithTwoVersionsAsync();
        Assert.Equal(HttpStatusCode.Created, (await RestoreAsync("alice", id, 1)).StatusCode);
        var v2 = await VaultFactory.ReadAsync<VersionResponse>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}/versions/2"));
        Assert.Equal("second", v2.Content);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Missing_version_is_404()
    {
        var id = await WithTwoVersionsAsync();
        Assert.Equal(HttpStatusCode.Created, (await RestoreAsync("alice", id, 2)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await RestoreAsync("alice", id, 9)).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Reader_gets_403_and_stranger_404()
    {
        var id = await WithTwoVersionsAsync();
        await GrantAsync(id, "bob", "Read");
        Assert.Equal(HttpStatusCode.Forbidden, (await RestoreAsync("bob", id, 1)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await RestoreAsync("mallory", id, 1)).StatusCode);
    }
}

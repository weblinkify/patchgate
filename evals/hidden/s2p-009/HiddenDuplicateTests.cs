using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenDuplicateTests : IAsyncLifetime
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

    [Fact]
    public async Task Going_back_to_older_content_is_allowed()
    {
        var id = await CreateAsync("alice", content: "a");
        await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "b" });
        var back = await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "a" });
        Assert.Equal(HttpStatusCode.Created, back.StatusCode);
    }

    [Fact]
    public async Task Writer_gets_409_too()
    {
        var id = await CreateAsync("alice", content: "x");
        await GrantAsync(id, "bob", "Write");
        var response = await _factory.ClientFor("bob").PostAsJsonAsync($"/documents/{id}/versions", new { content = "x" });
        Assert.Equal(HttpStatusCode.Conflict, response.StatusCode);
    }

    [Fact]
    public async Task Reader_still_gets_403_not_409()
    {
        var id = await CreateAsync("alice", content: "x");
        await GrantAsync(id, "bob", "Read");
        var response = await _factory.ClientFor("bob").PostAsJsonAsync($"/documents/{id}/versions", new { content = "x" });
        Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
    }
}

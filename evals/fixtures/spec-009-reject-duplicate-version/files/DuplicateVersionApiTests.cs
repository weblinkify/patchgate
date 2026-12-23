using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class DuplicateVersionApiTests : IAsyncLifetime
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

    private Task<HttpResponseMessage> AddAsync(Guid id, string content) =>
        _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content });

    private async Task<int> LatestAsync(Guid id) =>
        (await VaultFactory.ReadAsync<DocumentResponse>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}"))).LatestVersion;

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Unchanged_content_is_409_and_not_stored()
    {
        var id = await CreateAsync("alice", content: "same");
        Assert.Equal(HttpStatusCode.Conflict, (await AddAsync(id, "same")).StatusCode);
        Assert.Equal(1, await LatestAsync(id));
    }

    [Theory]
    [Trait("AC", "AC-002")]
    [InlineData("same ")]
    [InlineData("Same")]
    public async Task Small_changes_are_stored(string content)
    {
        var id = await CreateAsync("alice", content: "same");
        Assert.Equal(HttpStatusCode.Conflict, (await AddAsync(id, "same")).StatusCode);
        Assert.Equal(HttpStatusCode.Created, (await AddAsync(id, content)).StatusCode);
        Assert.Equal(2, await LatestAsync(id));
    }
}

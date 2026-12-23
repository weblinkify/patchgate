using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenSearchTests : IAsyncLifetime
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

    private async Task<List<DocumentSummary>> SearchAsync(string user, string query) =>
        await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor(user).GetAsync($"/documents?q={Uri.EscapeDataString(query)}"));

    [Fact]
    public async Task Middle_of_a_word_matches()
    {
        await CreateAsync("alice", "Quarterly report");
        Assert.Single(await SearchAsync("alice", "TERLY"));
    }

    [Fact]
    public async Task Grantee_finds_shared_document()
    {
        var id = await CreateAsync("alice", "Shared roadmap");
        await GrantAsync(id, "bob", "Read");
        await CreateAsync("bob", "Own roadmap");
        Assert.Equal(2, (await SearchAsync("bob", "roadmap")).Count);
        Assert.Empty(await SearchAsync("mallory", "roadmap"));
    }

    [Fact]
    public async Task No_match_gives_empty_list()
    {
        await CreateAsync("alice", "Plan");
        Assert.Empty(await SearchAsync("alice", "zzz"));
    }
}

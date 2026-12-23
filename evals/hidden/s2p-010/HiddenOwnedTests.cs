using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenOwnedTests : IAsyncLifetime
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
    public async Task Write_grant_does_not_count_as_owned()
    {
        var id = await CreateAsync("alice", "Team doc");
        await GrantAsync(id, "bob", "Write");
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("bob").GetAsync("/documents?owned=true"));
        Assert.Empty(list);
    }

    [Fact]
    public async Task Owner_sees_all_own_documents()
    {
        await CreateAsync("alice", "One");
        await CreateAsync("alice", "Two");
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("alice").GetAsync("/documents?owned=true"));
        Assert.Equal(2, list.Count);
    }

    [Fact]
    public async Task Others_documents_never_appear()
    {
        await CreateAsync("mallory", "Private");
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("alice").GetAsync("/documents?owned=true"));
        Assert.Empty(list);
    }
}

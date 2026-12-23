using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenDeleteTests : IAsyncLifetime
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
    public async Task Deleting_twice_gives_404()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.NoContent, (await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    public async Task Old_versions_are_gone()
    {
        var id = await CreateAsync("alice");
        await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "v2" });
        await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}");
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("alice").GetAsync($"/documents/{id}/versions/1")).StatusCode);
    }

    [Fact]
    public async Task Other_documents_are_not_touched()
    {
        var keep = await CreateAsync("alice", "Keep");
        var drop = await CreateAsync("alice", "Drop");
        await _factory.ClientFor("alice").DeleteAsync($"/documents/{drop}");
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("alice").GetAsync("/documents"));
        Assert.Equal(keep, Assert.Single(list).Id);
    }
}

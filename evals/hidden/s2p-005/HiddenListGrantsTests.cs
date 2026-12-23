using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenListGrantsTests : IAsyncLifetime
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
    public async Task New_document_has_no_grants()
    {
        var id = await CreateAsync("alice");
        var grants = await VaultFactory.ReadAsync<List<GrantResponse>>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}/grants"));
        Assert.Empty(grants);
    }

    [Fact]
    public async Task Grants_of_other_documents_are_not_listed()
    {
        var a = await CreateAsync("alice", "A");
        var b = await CreateAsync("alice", "B");
        await GrantAsync(b, "zoe", "Read");
        var grants = await VaultFactory.ReadAsync<List<GrantResponse>>(await _factory.ClientFor("alice").GetAsync($"/documents/{a}/grants"));
        Assert.Empty(grants);
    }

    [Fact]
    public async Task Reader_gets_403()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "ivan", "Read");
        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.ClientFor("ivan").GetAsync($"/documents/{id}/grants")).StatusCode);
    }
}

using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenRestoreTests : IAsyncLifetime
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
    public async Task Restoring_the_latest_still_adds_a_version()
    {
        var id = await CreateAsync("alice", content: "only");
        var response = await _factory.ClientFor("alice").PostAsync($"/documents/{id}/versions/1/restore", null);
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        Assert.Equal(2, (await VaultFactory.ReadAsync<VersionResponse>(response)).Number);
    }

    [Fact]
    public async Task Restore_on_missing_document_is_404()
    {
        var response = await _factory.ClientFor("alice").PostAsync($"/documents/{Guid.NewGuid()}/versions/1/restore", null);
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task Restored_content_is_the_documents_content()
    {
        var id = await CreateAsync("alice", content: "alpha");
        await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "beta" });
        await _factory.ClientFor("alice").PostAsJsonAsync($"/documents/{id}/versions", new { content = "gamma" });
        await _factory.ClientFor("alice").PostAsync($"/documents/{id}/versions/2/restore", null);
        var doc = await VaultFactory.ReadAsync<DocumentResponse>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}"));
        Assert.Equal(("beta", 4), (doc.Content, doc.LatestVersion));
    }
}

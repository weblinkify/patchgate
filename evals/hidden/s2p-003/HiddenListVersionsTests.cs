using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenListVersionsTests : IAsyncLifetime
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
    public async Task Write_grantee_sees_all_versions_including_their_own()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "erin", "Write");
        for (var i = 2; i <= 4; i++)
        {
            await _factory.ClientFor("erin").PostAsJsonAsync($"/documents/{id}/versions", new { content = $"v{i}" });
        }

        var versions = await VaultFactory.ReadAsync<List<VersionSummary>>(await _factory.ClientFor("erin").GetAsync($"/documents/{id}/versions"));
        Assert.Equal([1, 2, 3, 4], versions.Select(v => v.Number));
        Assert.Equal("erin", versions[^1].AuthorId);
    }

    [Fact]
    public async Task Revoked_user_gets_404()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}/grants/bob");
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}/versions")).StatusCode);
    }

    [Fact]
    public async Task Missing_document_gets_404()
    {
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("alice").GetAsync($"/documents/{Guid.NewGuid()}/versions")).StatusCode);
    }
}

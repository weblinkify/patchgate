using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class ListVersionsApiTests : IAsyncLifetime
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

    private Task<HttpResponseMessage> AddVersionAsync(string user, Guid id, string content) =>
        _factory.ClientFor(user).PostAsJsonAsync($"/documents/{id}/versions", new { content });

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Versions_are_listed_in_order_with_authors()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        await AddVersionAsync("bob", id, "v2");
        await AddVersionAsync("alice", id, "v3");

        var versions = await VaultFactory.ReadAsync<List<VersionSummary>>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}/versions"));
        Assert.Equal([1, 2, 3], versions.Select(v => v.Number));
        Assert.Equal(["alice", "bob", "alice"], versions.Select(v => v.AuthorId));
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Listing_does_not_include_content()
    {
        var id = await CreateAsync("alice", content: "secret plan");
        var json = await (await _factory.ClientFor("alice").GetAsync($"/documents/{id}/versions")).Content.ReadAsStringAsync();
        Assert.Contains("\"number\":1", json, StringComparison.Ordinal);
        Assert.DoesNotContain("secret plan", json, StringComparison.Ordinal);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Reader_can_list_and_stranger_gets_404()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        var reader = await _factory.ClientFor("bob").GetAsync($"/documents/{id}/versions");
        Assert.Equal(HttpStatusCode.OK, reader.StatusCode);
        Assert.Single(await VaultFactory.ReadAsync<List<VersionSummary>>(reader));
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("mallory").GetAsync($"/documents/{id}/versions")).StatusCode);
    }
}

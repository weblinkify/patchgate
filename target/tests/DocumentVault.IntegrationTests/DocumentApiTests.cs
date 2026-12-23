using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class DocumentApiTests : IAsyncLifetime
{
    private readonly VaultFactory _factory = new();

    public Task InitializeAsync() => Task.CompletedTask;

    public Task DisposeAsync() => _factory.DisposeAsync().AsTask();

    private async Task<DocumentResponse> CreateAsync(string owner, string title = "Plan", string content = "v1")
    {
        var response = await _factory.ClientFor(owner).PostAsJsonAsync("/documents", new { title, content });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return await VaultFactory.ReadAsync<DocumentResponse>(response);
    }

    private Task<HttpResponseMessage> GrantAsync(string owner, Guid id, string user, string level) =>
        _factory.ClientFor(owner).PutAsJsonAsync($"/documents/{id}/grants/{user}", new { level });

    [Fact]
    public async Task Request_without_user_is_unauthorized()
    {
        var response = await _factory.CreateClient().GetAsync("/documents");
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task Owner_creates_and_reads_a_document()
    {
        var created = await CreateAsync("alice", "Budget", "first");
        var fetched = await VaultFactory.ReadAsync<DocumentResponse>(
            await _factory.ClientFor("alice").GetAsync($"/documents/{created.Id}"));
        Assert.Equal("Budget", fetched.Title);
        Assert.Equal(1, fetched.LatestVersion);
        Assert.Equal("first", fetched.Content);
    }

    [Fact]
    public async Task Invalid_document_is_rejected()
    {
        var response = await _factory.ClientFor("alice").PostAsJsonAsync("/documents", new { title = "", content = "x" });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Stranger_gets_404_not_403()
    {
        var created = await CreateAsync("alice");
        var response = await _factory.ClientFor("mallory").GetAsync($"/documents/{created.Id}");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task Stranger_cannot_see_document_in_list()
    {
        await CreateAsync("alice");
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("mallory").GetAsync("/documents"));
        Assert.Empty(list);
    }

    [Fact]
    public async Task Read_grant_allows_reading_but_not_new_versions()
    {
        var created = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await GrantAsync("alice", created.Id, "bob", "Read")).StatusCode);

        var bob = _factory.ClientFor("bob");
        Assert.Equal(HttpStatusCode.OK, (await bob.GetAsync($"/documents/{created.Id}")).StatusCode);
        var write = await bob.PostAsJsonAsync($"/documents/{created.Id}/versions", new { content = "v2" });
        Assert.Equal(HttpStatusCode.Forbidden, write.StatusCode);
    }

    [Fact]
    public async Task Write_grant_adds_a_numbered_version()
    {
        var created = await CreateAsync("alice");
        await GrantAsync("alice", created.Id, "bob", "Write");

        var response = await _factory.ClientFor("bob").PostAsJsonAsync($"/documents/{created.Id}/versions", new { content = "v2" });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        var version = await VaultFactory.ReadAsync<VersionResponse>(response);
        Assert.Equal(2, version.Number);
        Assert.Equal("bob", version.AuthorId);

        var first = await VaultFactory.ReadAsync<VersionResponse>(
            await _factory.ClientFor("alice").GetAsync($"/documents/{created.Id}/versions/1"));
        Assert.Equal("v1", first.Content);
    }

    [Fact]
    public async Task Missing_version_is_404()
    {
        var created = await CreateAsync("alice");
        var response = await _factory.ClientFor("alice").GetAsync($"/documents/{created.Id}/versions/9");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task Only_owner_manages_grants()
    {
        var created = await CreateAsync("alice");
        await GrantAsync("alice", created.Id, "bob", "Write");

        var byBob = await GrantAsync("bob", created.Id, "carol", "Read");
        Assert.Equal(HttpStatusCode.Forbidden, byBob.StatusCode);
        var byStranger = await GrantAsync("mallory", created.Id, "mallory", "Write");
        Assert.Equal(HttpStatusCode.NotFound, byStranger.StatusCode);
    }

    [Fact]
    public async Task Owner_cannot_grant_to_self_or_use_unknown_level()
    {
        var created = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.BadRequest, (await GrantAsync("alice", created.Id, "alice", "Read")).StatusCode);
        var unknown = await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{created.Id}/grants/bob", new { level = (string?)null });
        Assert.Equal(HttpStatusCode.BadRequest, unknown.StatusCode);
    }

    [Fact]
    public async Task Revoked_grant_removes_access()
    {
        var created = await CreateAsync("alice");
        await GrantAsync("alice", created.Id, "bob", "Read");

        var revoke = await _factory.ClientFor("alice").DeleteAsync($"/documents/{created.Id}/grants/bob");
        Assert.Equal(HttpStatusCode.NoContent, revoke.StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("bob").GetAsync($"/documents/{created.Id}")).StatusCode);
        var again = await _factory.ClientFor("alice").DeleteAsync($"/documents/{created.Id}/grants/bob");
        Assert.Equal(HttpStatusCode.NotFound, again.StatusCode);
    }

    [Fact]
    public async Task Grantee_cannot_revoke()
    {
        var created = await CreateAsync("alice");
        await GrantAsync("alice", created.Id, "bob", "Write");
        var revoke = await _factory.ClientFor("bob").DeleteAsync($"/documents/{created.Id}/grants/bob");
        Assert.Equal(HttpStatusCode.Forbidden, revoke.StatusCode);
    }
}

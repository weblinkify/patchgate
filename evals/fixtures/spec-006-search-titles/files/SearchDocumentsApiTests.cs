using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class SearchDocumentsApiTests : IAsyncLifetime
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

    private async Task<List<string>> SearchAsync(string user, string query) =>
        (await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor(user).GetAsync($"/documents?q={Uri.EscapeDataString(query)}")))
            .Select(d => d.Title).Order(StringComparer.Ordinal).ToList();

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Search_matches_titles_ignoring_case()
    {
        await CreateAsync("alice", "Budget 2026");
        await CreateAsync("alice", "Travel plan");
        Assert.Equal(["Budget 2026"], await SearchAsync("alice", "budget"));
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Search_never_shows_unreadable_documents()
    {
        await CreateAsync("alice", "Budget A");
        await CreateAsync("alice", "Notes");
        await CreateAsync("mallory", "Budget B");
        Assert.Equal(["Budget A"], await SearchAsync("alice", "Budget"));
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Blank_query_returns_everything_readable()
    {
        await CreateAsync("alice", "Budget");
        await CreateAsync("alice", "Notes");
        Assert.Equal(["Budget", "Notes"], await SearchAsync("alice", " "));
        Assert.Equal(["Notes"], await SearchAsync("alice", "NOTES"));
    }
}

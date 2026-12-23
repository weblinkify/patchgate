using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class OwnedFilterApiTests : IAsyncLifetime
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

    private async Task<List<string>> ListAsync(string query) =>
        (await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("bob").GetAsync($"/documents{query}")))
            .Select(d => d.Title).Order(StringComparer.Ordinal).ToList();

    private async Task SetupAsync()
    {
        await CreateAsync("bob", "Mine");
        var shared = await CreateAsync("alice", "Shared");
        await GrantAsync(shared, "bob", "Read");
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Owned_true_shows_only_own_documents()
    {
        await SetupAsync();
        Assert.Equal(["Mine"], await ListAsync("?owned=true"));
    }

    [Theory]
    [Trait("AC", "AC-002")]
    [InlineData("")]
    [InlineData("?owned=false")]
    public async Task Default_list_is_unchanged(string query)
    {
        await SetupAsync();
        Assert.Equal(["Mine"], await ListAsync("?owned=true"));
        Assert.Equal(["Mine", "Shared"], await ListAsync(query));
    }
}

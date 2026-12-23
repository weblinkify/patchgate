using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class DeleteDocumentApiTests : IAsyncLifetime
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
    [Trait("AC", "AC-001")]
    public async Task Owner_deletes_and_then_gets_404()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.NoContent, (await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("alice").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Grantee_loses_access_after_delete()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        Assert.Equal(HttpStatusCode.NoContent, (await _factory.ClientFor("alice").DeleteAsync($"/documents/{id}")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}")).StatusCode);
        Assert.Empty(await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("bob").GetAsync("/documents")));
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Writer_gets_403_and_document_survives()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.ClientFor("bob").DeleteAsync($"/documents/{id}")).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _factory.ClientFor("alice").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Stranger_gets_404()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("mallory").DeleteAsync($"/documents/{id}")).StatusCode);
    }
}

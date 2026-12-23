using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenRenameTests : IAsyncLifetime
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
    public async Task Grantee_sees_the_new_title_in_the_list()
    {
        var id = await CreateAsync("alice", "Old name");
        await GrantAsync(id, "carol", "Read");
        var rename = await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/title", new { title = "New name" });
        Assert.Equal(HttpStatusCode.OK, rename.StatusCode);
        var list = await VaultFactory.ReadAsync<List<DocumentSummary>>(await _factory.ClientFor("carol").GetAsync("/documents"));
        Assert.Equal("New name", Assert.Single(list).Title);
    }

    [Theory]
    [InlineData(200, HttpStatusCode.OK)]
    [InlineData(201, HttpStatusCode.BadRequest)]
    public async Task Title_length_limit_is_200(int length, HttpStatusCode expected)
    {
        var id = await CreateAsync("alice");
        var rename = await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/title", new { title = new string('t', length) });
        Assert.Equal(expected, rename.StatusCode);
    }

    [Fact]
    public async Task Write_grantee_of_another_document_gets_404()
    {
        var mine = await CreateAsync("alice");
        var other = await CreateAsync("alice", "Other");
        await GrantAsync(other, "dave", "Write");
        var rename = await _factory.ClientFor("dave").PutAsJsonAsync($"/documents/{mine}/title", new { title = "x" });
        Assert.Equal(HttpStatusCode.NotFound, rename.StatusCode);
    }
}

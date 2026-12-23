using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class RenameDocumentApiTests : IAsyncLifetime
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

    private Task<HttpResponseMessage> RenameAsync(string user, Guid id, string? title) =>
        _factory.ClientFor(user).PutAsJsonAsync($"/documents/{id}/title", new { title });

    private async Task<string> TitleAsync(Guid id) =>
        (await VaultFactory.ReadAsync<DocumentResponse>(await _factory.ClientFor("alice").GetAsync($"/documents/{id}"))).Title;

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Owner_renames_a_document()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await RenameAsync("alice", id, "Final plan")).StatusCode);
        Assert.Equal("Final plan", await TitleAsync(id));
    }

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Writer_can_rename()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        Assert.Equal(HttpStatusCode.OK, (await RenameAsync("bob", id, "Bob's plan")).StatusCode);
        Assert.Equal("Bob's plan", await TitleAsync(id));
    }

    [Theory]
    [Trait("AC", "AC-002")]
    [InlineData("")]
    [InlineData("   ")]
    public async Task Blank_title_is_rejected_and_title_kept(string title)
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.BadRequest, (await RenameAsync("alice", id, title)).StatusCode);
        Assert.Equal("Plan", await TitleAsync(id));
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Too_long_title_is_rejected()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.BadRequest, (await RenameAsync("alice", id, new string('x', 201))).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Reader_gets_403()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Read");
        Assert.Equal(HttpStatusCode.Forbidden, (await RenameAsync("bob", id, "Mine now")).StatusCode);
        Assert.Equal("Plan", await TitleAsync(id));
    }

    [Fact]
    [Trait("AC", "AC-003")]
    public async Task Stranger_gets_404_while_owner_can_rename()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await RenameAsync("alice", id, "Renamed")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await RenameAsync("mallory", id, "Owned")).StatusCode);
    }
}

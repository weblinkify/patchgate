using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenTransferTests : IAsyncLifetime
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
    public async Task Over_long_user_id_is_400()
    {
        var id = await CreateAsync("alice");
        var response = await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/owner", new { userId = new string('u', 65) });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Other_grants_survive_the_transfer()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "carol", "Read");
        await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/owner", new { userId = "bob" });
        Assert.Equal(HttpStatusCode.OK, (await _factory.ClientFor("carol").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    public async Task Previous_owner_cannot_transfer_back()
    {
        var id = await CreateAsync("alice");
        await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/owner", new { userId = "bob" });
        var again = await _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/owner", new { userId = "alice" });
        Assert.Equal(HttpStatusCode.NotFound, again.StatusCode);
    }
}

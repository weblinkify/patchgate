using System.Text.Json.Serialization;
using DocumentVault.Api;
using DocumentVault.Storage;

var builder = WebApplication.CreateBuilder(args);

var connectionString = builder.Configuration.GetConnectionString("Vault") ?? "Data Source=documentvault.db";
builder.Services.AddSingleton<IDocumentStore>(_ => new SqliteDocumentStore(connectionString));
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.ConfigureHttpJsonOptions(options =>
    options.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));

var app = builder.Build();
app.Services.GetRequiredService<IDocumentStore>().Initialize();
app.MapDocumentEndpoints();
app.Run();

// Makes the generated Program class visible to WebApplicationFactory in the integration tests.
public partial class Program;

using DocumentVault.Documents;

namespace DocumentVault.UnitTests;

public class DocumentRulesTests
{
    private static DocumentVersion Version(int number) =>
        new(Guid.Empty, number, "x", "u", DateTimeOffset.UnixEpoch);

    [Fact]
    public void First_version_is_one() => Assert.Equal(1, DocumentRules.NextVersionNumber([]));

    [Fact]
    public void Next_version_follows_the_highest_even_with_gaps() =>
        Assert.Equal(6, DocumentRules.NextVersionNumber([Version(1), Version(5), Version(2)]));

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    public void Blank_title_is_rejected(string? title) => Assert.NotEmpty(DocumentRules.ValidateTitle(title));

    [Fact]
    public void Title_at_the_limit_is_accepted() =>
        Assert.Empty(DocumentRules.ValidateTitle(new string('a', DocumentRules.MaxTitleLength)));

    [Fact]
    public void Title_over_the_limit_is_rejected() =>
        Assert.NotEmpty(DocumentRules.ValidateTitle(new string('a', DocumentRules.MaxTitleLength + 1)));

    [Fact]
    public void Missing_content_is_rejected() => Assert.NotEmpty(DocumentRules.ValidateContent(null));

    [Fact]
    public void Empty_content_is_allowed() => Assert.Empty(DocumentRules.ValidateContent(string.Empty));

    [Fact]
    public void Content_over_the_limit_is_rejected() =>
        Assert.NotEmpty(DocumentRules.ValidateContent(new string('a', DocumentRules.MaxContentLength + 1)));
}

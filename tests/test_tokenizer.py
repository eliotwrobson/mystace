from mystace.tokenize import TokenType, mustache_tokenizer


def test_tokenize() -> None:
    # TODO figure out what the original purpose of this was.
    n = 10
    names = {f"thing{i}": i for i in range(n)}
    template = "".join(R"{{" + name + R"}}" for name in names.keys())

    res = mustache_tokenizer(template)
    print(res)
    # print(mustache_tokenizer("aoe{{stuff}}uaoeu{{#thing}}a\noeua"))


def test_literals_between_tags() -> None:
    tokens = mustache_tokenizer("a\nb\n{{x}}c\nd\ne\n  {{>y}}")

    assert tokens == [
        (TokenType.LITERAL, "a\nb\n", 0),
        (TokenType.VARIABLE, "x", 0),
        (TokenType.LITERAL, "c\n", 0),
        (TokenType.LITERAL, "d\ne\n", 0),
        (TokenType.LITERAL, "  ", 0),
        (TokenType.PARTIAL, "y", 2),
    ]

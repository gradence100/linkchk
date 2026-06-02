# Test Document

This is a test file with various link types.

## Section One

Here is an [inline link](https://example.com/page).

Here is a [link with title](https://example.org "Example Title").

Here is a [broken external link](https://this-domain-does-not-exist-12345.com).

## Section Two

Relative link to [local file](local_file.md).

Relative link to [this file](test_data.md).

Anchor link to [Section One](#section-one).

Anchor link to [non-existent section](#no-such-section).

## Reference-style links

Here is a [reference link][ref1].

Here is another [ref style link][ref2].

Here is a [shortcut ref][].

[ref1]: https://example.com/reference
[ref2]: local_file.md
[shortcut ref]: https://example.com/shortcut

## Code blocks (should be ignored? but links won't be checked anyway)

```
https://example.com/in-code-block
```

## Images

![alt text](image.png)

## Empty link

[empty]()


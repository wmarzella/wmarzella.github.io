# notes to myself

A site that shows the posts written in Mataroa, in large black type on white, with a painting beside each one. Write and edit in Mataroa. This project holds no posts.

`SOURCE=<address of the blog> python3 build.py` copies the posts, the pages in the menu and their images and writes the site to `out/`. It needs only Python. If the blog is down, or its feed and its home page list different posts, the build stops and leaves the last good site in place.

`python3 tests/check.py` builds a small made-up blog and checks the result. Add `out <feed file>` to check the real site against the real feed. Any page that carries the name in the blog's old address fails. A post without a picture still goes out.

The front page shows the first two paragraphs of the introduction in Mataroa. The "Write back" links use the first email address on a page in the menu, and disappear if there is none. A quote on one of those pages shows in large type.

## Pictures

A post that starts with an image shows it as its picture, with the image's description as the credit. `pictures.json` holds the pictures for posts that do not.

1. `python3 picture.py "painter and painting" "another idea"` lists free pictures on Wikimedia Commons and saves small previews to `pictures-found/`.
2. `python3 picture.py --use "File:Name.jpg"` prints the line to paste at the top of the post.

It offers only pictures marked public domain or CC0. Commons often answers that its search is busy, so the script asks again and can take a minute.

The title of the image in Markdown, `![what it shows](address "Painting, Painter, year. Public domain, Wikimedia Commons")`, holds the credit when the description says what the picture shows.

## Notes in the margin

Write a footnote the Mataroa way: `[^name]` in the text, and `[^name]: the note` on a line of its own at the end. On a wide screen the note sits in the margin beside its number. On a phone the number opens it. Put `[^name]` straight after an image to set its credit beside it. In a post with footnotes the first picture sits above the text, because the notes use the space beside it.

## Publishing

GitHub rebuilds the site every hour. `SOURCE` is a secret in the repository settings. GitHub turns scheduled runs off after 60 days without a commit, and one click in the Actions tab turns them on again.

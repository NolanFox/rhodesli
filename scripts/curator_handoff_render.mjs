import { createBuilder } from "@content-collections/core";
import { MDXContent } from "@content-collections/mdx/react";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";

const [, , slug, output] = process.argv;
const builder = await createBuilder(resolve("content-collections.ts"));
await builder.build();
const { allStories } = await import("./.content-collections/generated/index.js");
const [story] = allStories;
if (allStories.length !== 1 || story.slug !== slug || story.status !== "preview") {
  throw new Error("The compiler must return exactly the selected preview story.");
}
function localImage({ src, alt }) {
  if (!src.startsWith(`/stories/${slug}/`) || !/^photo-[a-f0-9]{24}\.jpg$/.test(src.split("/").at(-1))) {
    throw new Error("Unexpected preview photograph.");
  }
  return React.createElement("img", { src: "public" + src, alt: alt || "" });
}
const html = React.createElement("html", { lang: "en" },
  React.createElement("head", null,
    React.createElement("meta", { charSet: "utf-8" }),
    React.createElement("meta", { name: "viewport", content: "width=device-width,initial-scale=1" }),
    React.createElement("title", null, story.title),
    React.createElement("style", null, "body{max-width:48rem;margin:2rem auto;padding:0 1rem;font:1.1rem/1.5 system-ui;color:#26352e;background:#fcfaf5}img{display:block;max-width:100%;height:auto}")),
  React.createElement("body", null, React.createElement("main", null,
    React.createElement("h1", null, story.title),
    React.createElement(MDXContent, { code: story.mdx, components: { img: localImage } }))));
writeFileSync(output, "<!doctype html>" + renderToStaticMarkup(html));

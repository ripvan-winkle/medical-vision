export type LibraryEntry = {
  knowledge_id: string;
  version: string;
  label: string;
  corpus_version: string;
  concept: { text: string };
  excerpt: { text: string };
  limitation: string;
  source: { title: string; organization: string; version: string; location: string; url: string };
  license: { name: string; url: string };
};

export function LibrarySource({ entry }: { entry: LibraryEntry }) {
  return <div className="library-source">
    <p>{entry.concept.text}</p>
    <blockquote>{entry.excerpt.text}</blockquote>
    <p>{entry.limitation}</p>
    <p>{entry.source.organization} · {entry.source.version} · {entry.source.location}</p>
    <p>语料版本 {entry.corpus_version}</p>
    <p className="library-digest">条目摘要 {entry.version}</p>
    <p>
      <a href={entry.source.url} target="_blank" rel="noreferrer">{entry.source.title}</a>
      {" · "}<a href={entry.license.url} target="_blank" rel="noreferrer">{entry.license.name}</a>
    </p>
  </div>;
}

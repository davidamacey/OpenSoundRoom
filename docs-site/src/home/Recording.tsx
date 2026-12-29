import type {ReactNode} from 'react';
import useBaseUrl from '@docusaurus/useBaseUrl';

export type Picture = {src: string; still: string; alt: string};

/** A recording of the app, as a still picture for people who asked their system for less motion. */
export default function Recording({picture, className}: {picture: Picture; className: string}): ReactNode {
  return (
    <picture>
      <source media="(prefers-reduced-motion: reduce)" srcSet={useBaseUrl(picture.still)} />
      <img className={className} src={useBaseUrl(picture.src)} alt={picture.alt} loading="lazy" />
    </picture>
  );
}

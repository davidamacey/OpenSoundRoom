import type {ReactNode} from 'react';
import Link from '@docusaurus/Link';
import CodeBlock from '@theme/CodeBlock';
import Layout from '@theme/Layout';

import {siteConfig} from '../../site.config';
import {hero, programs, promises, start, tasks, watch} from '../home/content';
import Recording from '../home/Recording';
import SoundStrip from '../home/SoundStrip';
import styles from './index.module.css';

export default function Home(): ReactNode {
  return (
    <Layout description={siteConfig.tagline}>
      <header className={styles.hero}>
        <div className={styles.inner}>
          <div className={styles.words}>
            <h1>{hero.title}</h1>
            <div>
              <p>{hero.lead}</p>
              <div className={styles.actions}>
                <Link className={styles.primary} to={hero.primary.to}>
                  {hero.primary.label}
                </Link>
                <Link className={styles.secondary} to={hero.secondary.to}>
                  {hero.secondary.label}
                </Link>
              </div>
            </div>
          </div>
          <SoundStrip />
        </div>
      </header>

      <main>
        <section className={styles.section}>
          <h2>{watch.heading}</h2>
          <div className={styles.watch}>
            <figure>
              <Recording picture={watch.picture} className={styles.shot} />
              <figcaption>{watch.note}</figcaption>
            </figure>
            <ol>
              {watch.steps.map((step) => (
                <li key={step.title}>
                  <h3>{step.title}</h3>
                  <p>{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <div className={styles.band}>
          <section className={styles.section}>
            <h2>{promises.heading}</h2>
            <div className={styles.promises}>
              {promises.items.map((item) => (
                <div key={item.title}>
                  <h3>{item.title}</h3>
                  <p>{item.text}</p>
                </div>
              ))}
            </div>
          </section>
        </div>

        <section className={styles.section}>
          <h2>{tasks.heading}</h2>
          <div className={styles.pair}>
            {tasks.items.map((task) => (
              <div key={task.title}>
                <Recording picture={task.picture} className={styles.shot} />
                <h3>{task.title}</h3>
                <p>{task.text}</p>
                <Link to={task.link.to}>{task.link.label}</Link>
              </div>
            ))}
          </div>
        </section>

        <div className={styles.band}>
          <section className={`${styles.section} ${styles.split}`}>
            <div>
              <h2>{programs.heading}</h2>
              <p>{programs.text}</p>
              <p className={styles.links}>
                {programs.links.map((link) => (
                  <Link key={link.to} to={link.to}>
                    {link.label}
                  </Link>
                ))}
              </p>
            </div>
            <CodeBlock language="bash">{programs.code}</CodeBlock>
          </section>
        </div>

        <section className={`${styles.section} ${styles.split}`}>
          <div>
            <h2>{start.heading}</h2>
            <dl className={styles.needs}>
              {start.needs.map((need) => (
                <div key={need.name}>
                  <dt>{need.name}</dt>
                  <dd>{need.text}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div>
            <CodeBlock language="bash">{start.code}</CodeBlock>
            <p>{start.after}</p>
          </div>
        </section>
      </main>
    </Layout>
  );
}

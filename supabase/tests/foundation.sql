-- Transactional integration checks. Synthetic rows and temporary grants are rolled back.
begin;
set local statement_timeout = '10s';
set local plpgsql.check_asserts = on;

do $$
declare
  source uuid;
  version uuid;
  first_passage uuid;
  second_passage uuid;
  model uuid;
  nearest uuid;
  caught boolean := false;
  role_name text;
  table_name text;
begin
  assert exists (select 1 from pg_extension e join pg_namespace n on n.oid=e.extnamespace
    where e.extname='vector' and n.nspname='extensions'), 'pgvector missing';
  assert (select count(*)=6 and bool_and(rowsecurity) from pg_tables where schemaname='ccri'),
    'Six tables must have RLS';
  foreach role_name in array array['anon', 'authenticated'] loop
    assert not has_schema_privilege(role_name, 'ccri', 'USAGE'), 'Browser schema grant';
    foreach table_name in array array['sources', 'source_versions', 'passages',
                                    'ingestion_runs', 'embedding_models', 'passage_embeddings'] loop
      assert not has_table_privilege(role_name, 'ccri.' || table_name, 'SELECT'),
        'Browser table SELECT grant';
      assert not has_table_privilege(role_name, 'ccri.' || table_name, 'INSERT'),
        'Browser table INSERT grant';
      assert not has_table_privilege(role_name, 'ccri.' || table_name, 'UPDATE'),
        'Browser table UPDATE grant';
      assert not has_table_privilege(role_name, 'ccri.' || table_name, 'DELETE'),
        'Browser table DELETE grant';
    end loop;
  end loop;

  insert into ccri.sources (source_key, corpus_mode, category, title)
    values ('DB-TEST', 'demo', 'internships', 'Synthetic database check') returning id into source;
  insert into ccri.sources (source_key, corpus_mode, category, title)
    values ('DB-TEST', 'institutional', 'internships', 'Synthetic mode separation check');
  begin
    insert into ccri.sources (source_key, corpus_mode, category, title)
      values ('DB-TEST', 'demo', 'internships', 'Duplicate');
    raise exception 'Duplicate source key was accepted';
  exception when unique_violation then null;
  end;

  insert into ccri.source_versions (source_id, version_label, content_sha256, source_uri)
    values (source, '1', repeat('a',64), 'fixture://database-test') returning id into version;
  assert (select processing_status='pending' and review_status='not_submitted'
          and publication_status='unpublished' from ccri.source_versions where id=version),
    'New versions must be ineligible by default';
  begin
    insert into ccri.source_versions (source_id, version_label, content_sha256, source_uri)
      values (source, '2', repeat('a',64), 'fixture://duplicate-content');
    raise exception 'Duplicate content was accepted';
  exception when unique_violation then null;
  end;
  begin
    update ccri.source_versions set publication_status='published' where id=version;
    raise exception 'Unreviewed content was published';
  exception when check_violation then null;
  end;
  begin
    update ccri.source_versions set review_status='approved' where id=version;
    raise exception 'Approval without evidence was accepted';
  exception when check_violation then null;
  end;
  -- CCRI-04: a failed extraction cannot be published even with review evidence.
  begin
    update ccri.source_versions set processing_status='failed', review_status='approved',
      reviewed_by=gen_random_uuid(), reviewed_at=now(), approval_evidence='Synthetic test only',
      publication_status='published', published_by=gen_random_uuid(), published_at=now()
      where id=version;
    raise exception 'A failed extraction was published';
  exception when check_violation then null;
  end;
  begin
    update ccri.source_versions set content_sha256=repeat('b',64) where id=version;
  exception when raise_exception then caught := true;
  end;
  assert caught, 'Version content identity was mutated';
  update ccri.source_versions set processing_status='ready', review_status='approved',
    reviewed_by=gen_random_uuid(), reviewed_at=now(), approval_evidence='Synthetic test only',
    publication_status='published', published_by=gen_random_uuid(), published_at=now()
    where id=version;
  begin
    insert into ccri.source_versions (source_id, version_label, content_sha256, source_uri,
      processing_status, review_status, reviewed_by, reviewed_at, approval_evidence,
      publication_status, published_by, published_at)
      values (source, '2', repeat('c',64), 'fixture://replacement', 'ready', 'approved',
      gen_random_uuid(), now(), 'Synthetic test only', 'published', gen_random_uuid(), now());
    raise exception 'Two published versions were accepted';
  exception when unique_violation then null;
  end;

  insert into ccri.passages (source_version_id, ordinal, content, citation_location, page_number)
    values (version, 1, 'Internship application documents', 'Page 1', 1)
    returning id into first_passage;
  insert into ccri.passages (source_version_id, ordinal, content, citation_location, page_number)
    values (version, 2, 'Research publications', 'Page 2', 2)
    returning id into second_passage;
  begin
    insert into ccri.passages (source_version_id, ordinal, content, citation_location)
      values (version, 1, 'Duplicate', 'Page 1');
    raise exception 'Duplicate passage ordinal was accepted';
  exception when unique_violation then null;
  end;
  begin
    insert into ccri.passages (source_version_id, ordinal, content, citation_location)
      values (gen_random_uuid(), 1, 'Orphan', 'Page 1');
    raise exception 'Orphan passage was accepted';
  exception when foreign_key_violation then null;
  end;
  assert (select search_text @@ plainto_tsquery('english', 'internship')
          from ccri.passages where id=first_passage), 'Full-text representation missing';

  insert into ccri.embedding_models (provider, model_revision, dimensions)
    values ('synthetic-test', 'not-a-real-model', 3) returning id into model;
  insert into ccri.passage_embeddings (passage_id, embedding_model_id, dimensions, embedding)
    values (first_passage, model, 3, '[1,0,0]'), (second_passage, model, 3, '[0,1,0]');
  select passage_id into nearest from ccri.passage_embeddings where embedding_model_id=model
    order by embedding operator(extensions.<=>) '[1,0,0]'::extensions.vector limit 1;
  assert nearest=first_passage, 'Vector similarity ordering failed';
  begin
    update ccri.passage_embeddings set embedding='[1,0]' where passage_id=first_passage;
    raise exception 'Wrong vector dimensions were accepted';
  exception when check_violation then null;
  end;
  begin
    update ccri.passage_embeddings set dimensions=2, embedding='[1,0]'
      where passage_id=first_passage;
    raise exception 'Wrong model dimensions were accepted';
  exception when foreign_key_violation then null;
  end;

  insert into ccri.ingestion_runs (source_version_id, idempotency_key)
    values (version, 'DB-TEST-INGESTION');
  begin
    insert into ccri.ingestion_runs (source_version_id, idempotency_key)
      values (version, 'DB-TEST-INGESTION');
    raise exception 'Duplicate ingestion key was accepted';
  exception when unique_violation then null;
  end;
  begin
    update ccri.ingestion_runs set status='failed';
    raise exception 'Failed run without timing/error evidence was accepted';
  exception when check_violation then null;
  end;
end;
$$;

-- Check actual database-role behaviour, then RLS independently of schema/table grants.
set local role anon;
do $$ begin
  perform id from ccri.sources;
  raise exception 'Anonymous access was accepted';
exception when insufficient_privilege then null;
end $$;
reset role;
set local role authenticated;
do $$ begin
  perform id from ccri.source_versions;
  raise exception 'Ordinary authenticated access was accepted';
exception when insufficient_privilege then null;
end $$;
reset role;

grant usage on schema ccri to anon, authenticated;
grant select, insert, update, delete on all tables in schema ccri to anon, authenticated;
set local role anon;
do $$ begin
  assert (select count(*)=0 from ccri.sources), 'RLS leaked anonymous rows';
  begin
    insert into ccri.sources (source_key,corpus_mode,category,title)
      values ('DENIED','demo','overview','Denied');
    raise exception 'RLS accepted an anonymous write';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;
set local role authenticated;
do $$ declare table_name text; total bigint;
begin
  foreach table_name in array array['sources','source_versions','passages','ingestion_runs',
                                  'embedding_models','passage_embeddings'] loop
    execute format('select count(*) from ccri.%I',table_name) into total;
    assert total=0, 'RLS leaked authenticated rows';
  end loop;
  update ccri.sources set title='Denied';
  assert not found, 'RLS accepted an ordinary authenticated update';
  delete from ccri.source_versions;
  assert not found, 'RLS accepted an ordinary authenticated delete';
end $$;
reset role;
set local role service_role;
do $$ begin
  assert (select count(*)>=1 from ccri.sources), 'Trusted server cannot read corpus';
end $$;
reset role;

rollback;
select 'passed: pgvector, source integrity, publication constraints, ingestion keys, grants and RLS' as result;

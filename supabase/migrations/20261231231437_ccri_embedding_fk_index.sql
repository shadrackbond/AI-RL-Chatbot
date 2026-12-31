-- Cover both columns of the embedding-model foreign key.
drop index ccri.passage_embeddings_model;
create index passage_embeddings_model
  on ccri.passage_embeddings (embedding_model_id, dimensions);

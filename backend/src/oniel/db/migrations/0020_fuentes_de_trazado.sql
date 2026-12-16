-- Una curva o un túnel dentro del tramo puede proceder de otro plano. La fuente
-- principal sigue siendo la del punto medio. Las demás solo acreditan el trazado.
ALTER TABLE segments ADD COLUMN other_geometry_source_ids TEXT[] NOT NULL DEFAULT '{}';

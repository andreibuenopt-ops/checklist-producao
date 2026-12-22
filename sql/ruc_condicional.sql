-- RUC condicional: as perguntas de RUC só aparecem quando o operador responde SIM numa pergunta-porta.
-- Rodar DEPOIS de seed_refinador_ruc.sql. Seguro rodar 2 vezes. Não apaga nada.
do $$
declare
    tid  uuid := 'c8e53979-d7f8-4351-bdf8-1a4d6a8f835e';   -- Checklist de inspeções - Refinador (MDF 2)
    g1   uuid;
    g2   uuid;
    prox int;
begin
    select coalesce(max(ordem), 0) into prox from checklist_template_itens where template_id = tid;

    select id into g1 from checklist_template_itens where template_id = tid and pergunta = 'Houve saída de produção de RUC neste turno?';
    if g1 is null then
        insert into checklist_template_itens (template_id, ordem, pergunta, criticidade, tipo_resposta, subtema)
        values (tid, prox + 1, 'Houve saída de produção de RUC neste turno?', 'media', 'sim_nao', 'Saída de produção de RUC')
        returning id into g1;
    end if;

    select id into g2 from checklist_template_itens where template_id = tid and pergunta = 'Há produção de RUC neste turno?';
    if g2 is null then
        insert into checklist_template_itens (template_id, ordem, pergunta, criticidade, tipo_resposta, subtema)
        values (tid, prox + 2, 'Há produção de RUC neste turno?', 'media', 'sim_nao', 'Produção de RUC')
        returning id into g2;
    end if;

    update checklist_template_itens set pai_item_id = g1
     where template_id = tid and subtema = 'Saída de produção de RUC' and pai_item_id is null and id not in (g1, g2);
    update checklist_template_itens set pai_item_id = g2
     where template_id = tid and subtema = 'Produção de RUC' and pai_item_id is null and id not in (g1, g2);
end $$;

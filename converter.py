import os
import sys
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

NS = {"nfe": "http://www.portalfiscal.inf.br/nfe"}


def txt(node, path, default=""):
    if node is None:
        return default
    el = node.find(path, NS)
    if el is None or el.text is None:
        return default
    return el.text.strip()


def children(node, path):
    if node is None:
        return []
    return node.findall(path, NS)


def fmt(value, places=2):
    if value in (None, ""):
        value = "0"
    q = Decimal("1." + ("0" * places))
    return str(Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP))


def split_tag(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def build_line(code, *fields):
    return f"{code};" + ";".join("" if f is None else str(f) for f in fields)


def get_icms_node(imposto):
    icms = imposto.find("nfe:ICMS", NS) if imposto is not None else None
    if icms is None:
        return None, None
    for child in list(icms):
        return split_tag(child.tag), child
    return None, None


def split_long_text(text, first_prefix="7000", next_prefix="7200", max_len=1800):
    text = (text or "").strip()
    if not text:
        return []

    chunks = []
    pos = 0
    while pos < len(text):
        chunks.append(text[pos:pos + max_len])
        pos += max_len

    lines = [build_line(first_prefix, chunks[0])]
    for chunk in chunks[1:]:
        lines.append(build_line(next_prefix, "", chunk))
    return lines


def sum_item_vtottrib(inf_nfe):
    total = Decimal("0")
    found = False
    for det in children(inf_nfe, "nfe:det"):
        imposto = det.find("nfe:imposto", NS)
        vtottrib = txt(imposto, "nfe:vTotTrib")
        if vtottrib != "":
            total += Decimal(vtottrib)
            found = True
    return fmt(total, 2) if found else ""


def add_ipi_pis_cofins_blocks(lines, imposto):
    ipi = imposto.find("nfe:IPI", NS) if imposto is not None else None
    lines.append(build_line("3180", "", "", "", "", txt(ipi, "nfe:cEnq", "999")))

    ipi_trib = ipi.find("nfe:IPITrib", NS) if ipi is not None else None
    ipi_nt = ipi.find("nfe:IPINT", NS) if ipi is not None else None

    if ipi_trib is not None:
        lines.append(build_line(
            "3181",
            txt(ipi_trib, "nfe:CST", "99"),
            fmt(txt(ipi_trib, "nfe:vBC"), 2),
            fmt(txt(ipi_trib, "nfe:pIPI"), 4),
            fmt(txt(ipi_trib, "nfe:vIPI"), 2),
        ))
    elif ipi_nt is not None:
        lines.append(build_line("3190", txt(ipi_nt, "nfe:CST", "51")))
    else:
        lines.append(build_line("3181", "99", "0.00", "0.0000", "0.00"))

    pis = imposto.find("nfe:PIS", NS) if imposto is not None else None
    if pis is not None and len(list(pis)) > 0:
        pis_child = list(pis)[0]
        tag = split_tag(pis_child.tag)
        if tag in ("PISNT", "PISOutr") and txt(pis_child, "nfe:vBC") == "":
            lines.append(build_line("3220", txt(pis_child, "nfe:CST")))
        else:
            lines.append(build_line(
                "3200",
                txt(pis_child, "nfe:CST"),
                fmt(txt(pis_child, "nfe:vBC"), 2),
                fmt(txt(pis_child, "nfe:pPIS"), 4),
                fmt(txt(pis_child, "nfe:vPIS"), 2),
            ))

    cofins = imposto.find("nfe:COFINS", NS) if imposto is not None else None
    if cofins is not None and len(list(cofins)) > 0:
        cof_child = list(cofins)[0]
        tag = split_tag(cof_child.tag)
        if tag in ("COFINSNT", "COFINSOutr") and txt(cof_child, "nfe:vBC") == "":
            lines.append(build_line("3320", txt(cof_child, "nfe:CST")))
        else:
            lines.append(build_line(
                "3300",
                txt(cof_child, "nfe:CST"),
                fmt(txt(cof_child, "nfe:vBC"), 2),
                fmt(txt(cof_child, "nfe:pCOFINS"), 4),
                fmt(txt(cof_child, "nfe:vCOFINS"), 2),
            ))


def add_ibscbs_or_fallback_blocks(lines, imposto, vprod, qcom, ucom, cest):
    ibscbs = imposto.find("nfe:IBSCBS", NS) if imposto is not None else None

    if ibscbs is not None:
        gibscbs = ibscbs.find("nfe:gIBSCBS", NS)
        gibsuf = gibscbs.find("nfe:gIBSUF", NS) if gibscbs is not None else None
        gibsmun = gibscbs.find("nfe:gIBSMun", NS) if gibscbs is not None else None
        gcbs = gibscbs.find("nfe:gCBS", NS) if gibscbs is not None else None

        red_uf = gibsuf.find("nfe:gRed", NS) if gibsuf is not None else None
        red_mun = gibsmun.find("nfe:gRed", NS) if gibsmun is not None else None
        red_cbs = gcbs.find("nfe:gRed", NS) if gcbs is not None else None

        lines.append(build_line("3466", txt(ibscbs, "nfe:CST"), txt(ibscbs, "nfe:cClassTrib"), ""))
        lines.append(build_line("3467", fmt(txt(gibscbs, "nfe:vBC"), 2)))
        lines.append(build_line("3468", fmt(txt(gibsuf, "nfe:pIBSUF"), 4), fmt(txt(gibsuf, "nfe:vIBSUF"), 2)))
        lines.append(build_line("3471", fmt(txt(red_uf, "nfe:pRedAliq"), 4), fmt(txt(red_uf, "nfe:pAliqEfet"), 4)))
        lines.append(build_line("3474", fmt(txt(gibsmun, "nfe:pIBSMun"), 4), fmt(txt(gibsmun, "nfe:vIBSMun"), 2)))
        lines.append(build_line("3477", fmt(txt(red_mun, "nfe:pRedAliq"), 4), fmt(txt(red_mun, "nfe:pAliqEfet"), 4)))
        lines.append(build_line("3478", fmt(txt(gibscbs, "nfe:vIBS"), 2)))
        lines.append(build_line("3480", fmt(txt(gcbs, "nfe:pCBS"), 4), fmt(txt(gcbs, "nfe:vCBS"), 2)))
        lines.append(build_line("3483", fmt(txt(red_cbs, "nfe:pRedAliq"), 4), fmt(txt(red_cbs, "nfe:pAliqEfet"), 4)))
    else:
        ipi = imposto.find("nfe:IPI", NS) if imposto is not None else None
        ipi_trib = ipi.find("nfe:IPITrib", NS) if ipi is not None else None
        ipi_v = fmt(txt(ipi_trib, "nfe:vIPI"), 2) if ipi_trib is not None else "0.00"

        lines.append(build_line("3466", "200", "200000", ""))
        lines.append(build_line("3467", fmt(vprod, 2)))
        lines.append(build_line("3468", "0.1000", ipi_v))
        lines.append(build_line("3474", "0.0000", "0.00"))
        lines.append(build_line("3478", ipi_v))
        lines.append(build_line("3480", "0.9000", "0.00"))

    obs = f"Qtde: {fmt(qcom, 2)}{ucom}  Vlr Liquido: {fmt(vprod, 2)}"
    if cest:
        obs += f" CEST: {cest}"
    lines.append(build_line("3600", obs))
    lines.append(build_line("3750", fmt(vprod, 2)))


def convert_xml_to_ndd(xml_path, output_path=None):
    tree = ET.parse(xml_path)
    root = tree.getroot()

    inf_nfe = root.find(".//nfe:infNFe", NS)
    prot = root.find(".//nfe:protNFe/nfe:infProt", NS)
    if inf_nfe is None:
        raise ValueError("XML inválido: infNFe não encontrada.")

    ide = inf_nfe.find("nfe:ide", NS)
    emit = inf_nfe.find("nfe:emit", NS)
    emit_end = emit.find("nfe:enderEmit", NS) if emit is not None else None
    dest = inf_nfe.find("nfe:dest", NS)
    dest_end = dest.find("nfe:enderDest", NS) if dest is not None else None
    total = inf_nfe.find("nfe:total/nfe:ICMSTot", NS)
    total_ibscbs = inf_nfe.find("nfe:total/nfe:IBSCBSTot", NS)
    transp = inf_nfe.find("nfe:transp", NS)
    vol = transp.find("nfe:vol", NS) if transp is not None else None
    cobr = inf_nfe.find("nfe:cobr", NS)
    pags = children(inf_nfe, "nfe:pag/nfe:detPag")
    inf_adic = inf_nfe.find("nfe:infAdic", NS)
    retirada = inf_nfe.find("nfe:retirada", NS)

    chave = txt(prot, "nfe:chNFe") or inf_nfe.attrib.get("Id", "").replace("NFe", "")
    nfe_id = f"NFe{chave}"

    dh_emi = txt(ide, "nfe:dhEmi")
    dh_saida = txt(ide, "nfe:dhSaiEnt", dh_emi)

    lines = [
        build_line("0000", "4.00", "ENVIO"),
        build_line("1000", "000000000000001", ""),
        build_line("2000", "4.00", nfe_id),
        build_line(
            "2100",
            txt(ide, "nfe:cUF"),
            txt(ide, "nfe:cNF"),
            txt(ide, "nfe:natOp").upper(),
            txt(ide, "nfe:mod"),
            txt(ide, "nfe:serie"),
            txt(ide, "nfe:nNF"),
            dh_emi,
            dh_saida,
            txt(ide, "nfe:tpNF"),
            txt(ide, "nfe:idDest"),
            txt(ide, "nfe:cMunFG"),
            txt(ide, "nfe:tpImp"),
            txt(ide, "nfe:tpEmis"),
            txt(ide, "nfe:finNFe"),
            txt(ide, "nfe:indFinal"),
            txt(ide, "nfe:indPres"),
            txt(ide, "nfe:indIntermed", "0"),
            txt(ide, "nfe:procEmi"),
            txt(emit, "nfe:CRT"),
            txt(ide, "nfe:verProc"),
            "", "", "", ""
        ),
        build_line(
            "2200",
            txt(emit, "nfe:CNPJ"),
            txt(emit, "nfe:xNome"),
            txt(emit, "nfe:xFant"),
            txt(emit, "nfe:IE"),
            "", "", "", txt(emit, "nfe:CRT")
        ),
        build_line(
            "2210",
            txt(emit_end, "nfe:xLgr"),
            txt(emit_end, "nfe:nro"),
            txt(emit_end, "nfe:xCpl"),
            txt(emit_end, "nfe:xBairro"),
            txt(emit_end, "nfe:cMun"),
            txt(emit_end, "nfe:xMun").upper(),
            txt(emit_end, "nfe:UF"),
            txt(emit_end, "nfe:CEP"),
            txt(emit_end, "nfe:cPais", "1058"),
            txt(emit_end, "nfe:xPais", "BRASIL").upper(),
            txt(emit_end, "nfe:fone")
        )
    ]

    email_dest = txt(dest, "nfe:email")
    if email_dest:
        lines.append(build_line(
            "2300",
            txt(dest, "nfe:CNPJ"),
            txt(dest, "nfe:xNome"),
            txt(dest, "nfe:indIEDest"),
            txt(dest, "nfe:IE"),
            "", "", "0", email_dest
        ))
    else:
        lines.append(build_line(
            "2300",
            txt(dest, "nfe:CNPJ"),
            txt(dest, "nfe:xNome"),
            txt(dest, "nfe:indIEDest"),
            txt(dest, "nfe:IE"),
            "", "", "", ""
        ))

    lines.append(build_line(
        "2310",
        txt(dest_end, "nfe:xLgr"),
        txt(dest_end, "nfe:nro"),
        txt(dest_end, "nfe:xCpl"),
        txt(dest_end, "nfe:xBairro"),
        txt(dest_end, "nfe:cMun"),
        txt(dest_end, "nfe:xMun").upper(),
        txt(dest_end, "nfe:UF"),
        txt(dest_end, "nfe:CEP"),
        txt(dest_end, "nfe:cPais", "1058"),
        txt(dest_end, "nfe:xPais", "BRASIL").upper(),
        txt(dest_end, "nfe:fone")
    ))

    cnpj_2550 = txt(retirada, "nfe:CNPJ") or txt(dest, "nfe:CNPJ")
    if cnpj_2550:
        lines.append(build_line("2550", cnpj_2550))

    for det in children(inf_nfe, "nfe:det"):
        prod = det.find("nfe:prod", NS)
        imposto = det.find("nfe:imposto", NS)

        qcom = txt(prod, "nfe:qCom")
        ucom = txt(prod, "nfe:uCom")
        vprod = txt(prod, "nfe:vProd")
        cest = txt(prod, "nfe:CEST")

        lines.append(build_line(
            "3000",
            txt(prod, "nfe:cProd"),
            txt(prod, "nfe:cEAN"),
            txt(prod, "nfe:xProd"),
            txt(prod, "nfe:NCM"),
            "",
            cest,
            txt(prod, "nfe:indEscala", "S"),
            "", "", "",
            txt(prod, "nfe:CFOP"),
            ucom,
            fmt(qcom, 4),
            fmt(txt(prod, "nfe:vUnCom"), 10),
            fmt(vprod, 2),
            txt(prod, "nfe:cEANTrib"),
            txt(prod, "nfe:uTrib"),
            fmt(txt(prod, "nfe:qTrib"), 4),
            fmt(txt(prod, "nfe:vUnTrib"), 10),
            "", "", "", "",
            txt(prod, "nfe:indTot", "1"),
            "", "", "", "", "", "", "", "", "", "", ""
        ))

        icms_tag, icms_node = get_icms_node(imposto)
        if icms_tag == "ICMS00":
            lines.append(build_line(
                "3100",
                txt(icms_node, "nfe:orig"),
                txt(icms_node, "nfe:CST"),
                txt(icms_node, "nfe:modBC"),
                fmt(txt(icms_node, "nfe:vBC"), 2),
                fmt(txt(icms_node, "nfe:pICMS"), 4),
                fmt(txt(icms_node, "nfe:vICMS"), 2),
                "",
                ""
            ))
        elif icms_tag == "ICMSSN102":
            lines.append(build_line("3113", txt(icms_node, "nfe:orig"), txt(icms_node, "nfe:CSOSN"), "", "", ""))
        elif icms_tag == "ICMS60":
            lines.append(build_line(
                "3120",
                txt(icms_node, "nfe:orig"),
                txt(icms_node, "nfe:CST"),
                fmt(txt(icms_node, "nfe:vBCSTRet"), 2),
                fmt(txt(icms_node, "nfe:pICMSSTRet"), 4),
                fmt(txt(icms_node, "nfe:vICMSSTRet"), 2),
                "", "", "", "", "", "", fmt(txt(icms_node, "nfe:vICMSSubstituto"), 2)
            ))

        add_ipi_pis_cofins_blocks(lines, imposto)
        add_ibscbs_or_fallback_blocks(lines, imposto, vprod, qcom, ucom, cest)

    vtottrib = sum_item_vtottrib(inf_nfe)

    lines.append(build_line(
        "4000",
        fmt(txt(total, "nfe:vBC"), 2),
        fmt(txt(total, "nfe:vICMS"), 2),
        fmt(txt(total, "nfe:vICMSDeson"), 2),
        fmt(txt(total, "nfe:vFCP"), 2),
        "", "",
        fmt(txt(total, "nfe:vBCST"), 2),
        fmt(txt(total, "nfe:vST"), 2),
        fmt(txt(total, "nfe:vFCPST"), 2),
        fmt(txt(total, "nfe:vFCPSTRet"), 2),
        "0.00",
        fmt(txt(total, "nfe:vProd"), 2),
        fmt(txt(total, "nfe:vFrete"), 2),
        fmt(txt(total, "nfe:vSeg"), 2),
        fmt(txt(total, "nfe:vDesc"), 2),
        fmt(txt(total, "nfe:vII"), 2),
        fmt(txt(total, "nfe:vIPI"), 2),
        fmt(txt(total, "nfe:vIPIDevol"), 2),
        fmt(txt(total, "nfe:vPIS"), 2),
        fmt(txt(total, "nfe:vCOFINS"), 2),
        fmt(txt(total, "nfe:vOutro"), 2),
        fmt(txt(total, "nfe:vNF"), 2),
        vtottrib,
        "", "", "", "", "", ""
    ))

    lines.append(build_line("4350", fmt(txt(total_ibscbs, "nfe:vBCIBSCBS", txt(total, "nfe:vProd")), 2)))
    lines.append(build_line("4360", "0.00", "0.00", "0.00"))
    lines.append(build_line("4365", "0.00", "0.00", "0.00"))
    lines.append(build_line("4370", "0.00", "0.00", "0.00"))
    lines.append(build_line("4380", "0.00", "0.00", "0.00", "0.00", "0.00"))
    lines.append(build_line("4395", "0.00", "0.00"))
    lines.append(build_line("4400", fmt(txt(total, "nfe:vNF"), 2)))

    lines.append(build_line("5000", txt(transp, "nfe:modFrete", "0")))

    transporta = transp.find("nfe:transporta", NS) if transp is not None else None
    if transporta is not None:
        lines.append(build_line(
            "5100",
            txt(transporta, "nfe:CNPJ"),
            txt(transporta, "nfe:xNome"),
            txt(transporta, "nfe:IE"),
            txt(transporta, "nfe:xEnder"),
            txt(transporta, "nfe:xMun"),
            txt(transporta, "nfe:UF")
        ))

    if vol is not None:
        especie = txt(vol, "nfe:esp", "VOLUMES") if txt(vol, "nfe:qVol") else txt(vol, "nfe:esp")
        lines.append(build_line(
            "5700",
            txt(vol, "nfe:qVol"),
            especie,
            txt(vol, "nfe:marca"),
            txt(vol, "nfe:nVol"),
            fmt(txt(vol, "nfe:pesoL"), 3),
            fmt(txt(vol, "nfe:pesoB"), 3),
        ))

    # Use nNF in 6000, not nFat with zeros à esquerda
    lines.append(build_line(
        "6000",
        txt(ide, "nfe:nNF"),
        fmt(txt(cobr, "nfe:fat/nfe:vOrig", txt(total, "nfe:vNF")), 2),
        fmt(txt(cobr, "nfe:fat/nfe:vDesc", "0.00"), 2),
        fmt(txt(cobr, "nfe:fat/nfe:vLiq", txt(total, "nfe:vNF")), 2)
    ))

    first_dup = cobr.find("nfe:dup", NS) if cobr is not None else None
    if first_dup is not None:
        lines.append(build_line(
            "6100",
            txt(first_dup, "nfe:nDup"),
            txt(first_dup, "nfe:dVenc"),
            fmt(txt(first_dup, "nfe:vDup"), 2),
            ""
        ))
    elif pags:
        tpag = txt(pags[0], "nfe:tPag", "001")
        lines.append(build_line("6100", tpag.zfill(3), dh_emi[:10], fmt(txt(pags[0], "nfe:vPag"), 2), ""))

    lines.append(build_line("6500"))

    chosen = None
    for p in pags:
        if txt(p, "nfe:tPag") == "15":
            chosen = p
            break
    if chosen is None:
        for p in pags:
            if Decimal(txt(p, "nfe:vPag", "0")) > 0:
                chosen = p
                break
    if chosen is None and pags:
        chosen = pags[0]
    if chosen is not None:
        lines.append(build_line("6510", txt(chosen, "nfe:tPag"), fmt(txt(chosen, "nfe:vPag"), 2), "1", "", "", "", ""))

    lines.extend(split_long_text(txt(inf_adic, "nfe:infCpl")))

    lines.append(build_line(
        "40000",
        "",
        txt(prot, "nfe:tpAmb"),
        txt(prot, "nfe:verAplic"),
        txt(prot, "nfe:chNFe"),
        txt(prot, "nfe:dhRecbto"),
        txt(prot, "nfe:nProt"),
        txt(prot, "nfe:digVal"),
        txt(prot, "nfe:cStat"),
        txt(prot, "nfe:xMotivo"),
    ))

    if output_path is None:
        base = os.path.splitext(xml_path)[0]
        output_path = base + "_ndd.txt"

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        for line in lines:
            f.write(line + "\n")

    return output_path


def main():
    if len(sys.argv) < 2:
        print("Uso:")
        print("  python converter.py nota.xml")
        print("  python converter.py pasta_com_xmls")
        sys.exit(1)

    input_path = sys.argv[1]

    # Se passar UM arquivo, converte só ele (comportamento antigo)
    if os.path.isfile(input_path):
        out = convert_xml_to_ndd(input_path)
        print(f"Arquivo gerado: {out}")
        return

    # Se passar uma PASTA, percorre todos os XML e salva numerado
    if os.path.isdir(input_path):
        xml_files = sorted(
            f for f in os.listdir(input_path) if f.lower().endswith(".xml")
        )
        if not xml_files:
            print("Nenhum arquivo XML encontrado na pasta.")
            sys.exit(1)

        for i, name in enumerate(xml_files, start=1):
            xml_path = os.path.join(input_path, name)
            saida = os.path.join(input_path, f"nota{i}_ndd.txt")
            convert_xml_to_ndd(xml_path, saida)
            print(f"nota{i}  <-  {name}")

        print(f"\nPronto! {len(xml_files)} XML(s) convertidos.")
        return

    print("Caminho inválido.")
    sys.exit(1)


if __name__ == "__main__":
    main()

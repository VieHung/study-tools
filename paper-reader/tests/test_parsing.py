"""Kiểm thử các hàm phân tích thuần (không cần mạng)."""
import pymupdf as fitz
import pytest

from paper_reader import fetcher, library, pdftext


@pytest.mark.parametrize("q,kind,val", [
    ("https://arxiv.org/abs/2106.09685v2", "arxiv", "2106.09685"),
    ("https://arxiv.org/pdf/2305.14314", "arxiv", "2305.14314"),
    ("arXiv:1810.04805", "arxiv", "1810.04805"),
    ("2106.09685", "arxiv", "2106.09685"),
    ("10.18653/v1/N19-1423", "doi", "10.18653/v1/N19-1423"),
    ("https://doi.org/10.1145/3292500.3330701", "doi", "10.1145/3292500.3330701"),
    ("10.48550/arXiv.2106.09685", "arxiv", "2106.09685"),
    ("https://openreview.net/forum?id=nZeVKeeFYf9", "url", "https://openreview.net/forum?id=nZeVKeeFYf9"),
    ("Attention is all you need", "title", "Attention is all you need"),
])
def test_classify_query(q, kind, val):
    assert fetcher.classify_query(q) == (kind, val)


@pytest.mark.parametrize("ref,title", [
    ("N. Houlsby, A. Giurgiu, S. Jastrzebski, and S. Gelly. Parameter-efficient transfer learning for "
     "nlp. In International Conference on Machine Learning, pages 2790–2799. PMLR, 2019.",
     "Parameter-efficient transfer learning for nlp"),
    ("Hu, E. J., Shen, Y., Wallis, P. (2021). LoRA: Low-rank adaptation of large language models. In ICLR.",
     "LoRA: Low-rank adaptation of large language models"),
    ("Yonghui Wu, Mike Schuster, Zhifeng Chen, et al. 2016. Google's neural machine translation system: "
     "Bridging the gap between human and machine translation. arXiv preprint arXiv:1609.08144.",
     "Google's neural machine translation system: Bridging the gap between human and machine translation"),
    ('A. Vaswani et al., "Attention is all you need," in NeurIPS, 2017.', "Attention is all you need"),
])
def test_guess_title(ref, title):
    assert fetcher.guess_title_from_reference(ref) == title


def test_title_sim():
    assert fetcher.title_sim("LoRA: Low-Rank Adaptation of LLMs", "lora low rank adaptation of llms") > 0.95


def test_acronym():
    text = "We freeze weights and train Low-Rank Adaptation (LoRA) modules. LoRA is efficient."
    assert pdftext.find_acronym(text, "LoRA") == ("LoRA", "Low-Rank Adaptation")
    assert pdftext.find_acronym(text, "Low-Rank Adaptation") == ("LoRA", "Low-Rank Adaptation")
    assert pdftext.find_acronym("Bidirectional Encoder Representations from Transformers (BERT)", "BERT") \
        == ("BERT", "Bidirectional Encoder Representations from Transformers")


def test_expand_nums():
    assert pdftext._expand_nums("3, 5-7") == ["3", "5", "6", "7"]


def test_clean_term():
    assert library.clean_term("LoRA [28]") == "LoRA"
    assert library.clean_term("ELMo (Peters et al., 2018a)") == "ELMo"
    assert library.clean_term("adap-\ntation,") == "adaptation"


def _make_pdf(tmp_path, body_lines, refs):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in body_lines:
        page.insert_text((72, y), line, fontsize=10)
        y += 14
    page = doc.new_page()
    page.insert_text((72, 72), "References", fontsize=12)
    y = 100
    for r in refs:
        page.insert_text((72, y), r, fontsize=9)
        y += 24
    path = tmp_path / "t.pdf"
    doc.save(path)
    doc.close()
    return fitz.open(path)


def test_numeric_references_and_citation(tmp_path):
    doc = _make_pdf(tmp_path,
                    ["We build on LoRA [2] and adapters [1].", "Transformers [3] are popular."],
                    ["[1] N. Houlsby et al. Parameter-efficient transfer learning for nlp. ICML, 2019.",
                     "[2] E. J. Hu et al. Lora: Low-rank adaptation of large language models. 2021.",
                     "[3] A. Vaswani et al. Attention is all you need. NeurIPS, 2017."])
    refs = pdftext.extract_references(doc)
    assert [r.key for r in refs] == ["1", "2", "3"]
    hit = doc[0].search_for("LoRA")[0]
    c = pdftext.find_citation(doc, refs, 0, [tuple(hit)])
    assert c and c.method == "numeric" and c.refs[0].key == "2"
    # trích dẫn ở câu khác không được gán nhầm
    hit = doc[0].search_for("adapters")[0]
    c = pdftext.find_citation(doc, refs, 0, [tuple(hit)])
    assert c and c.refs[0].key == "1"


def test_definition_passages(tmp_path):
    doc = _make_pdf(tmp_path,
                    ["We propose Low-Rank Adaptation, or LoRA, which freezes the weights.",
                     "Table 1: LoRA results."], ["[1] Someone. Something. 2020."])
    ps = pdftext.find_definition_passages(doc, "LoRA")
    assert ps and ps[0].text.startswith("We propose Low-Rank Adaptation")


def test_table_text_is_not_prose():
    table = ("System MNLI-(m/mm) QQP QNLI SST-2 CoLA STS-B MRPC RTE Average 392k 363k 108k 67k 8.5k 5.7k "
             "3.5k 2.5k - Pre-OpenAI SOTA 80.6/80.1 66.1 82.3 93.2 35.0 81.0 86.0 61.7 74.0 BiLSTM+ELMo+Attn "
             "76.4/76.1 64.8 79.8 90.4 36.0 73.3 84.9 56.8 71.0 OpenAI GPT 82.1/81.4 70.3 87.4 91.3 45.4 80.0")
    assert not pdftext.looks_like_prose(table)
    assert pdftext.looks_like_table("System\nMNLI\nQQP\n392k\n363k\n80.6\n")
    assert pdftext.looks_like_prose("We propose Low-Rank Adaptation, or LoRA, which freezes the weights.")

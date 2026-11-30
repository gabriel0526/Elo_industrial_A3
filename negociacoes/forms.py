from decimal import Decimal

from django import forms

from materiais import valores

from .models import Negociacao

LIMITE_TOTAL = Decimal('9999999999.99')   # o recibo guarda o total com até 12 dígitos


class TermosForm(forms.ModelForm):
    """Termos da negociação: quantidade, preço, modalidade e logística."""

    class Meta:
        model = Negociacao
        fields = ['quantidade', 'preco', 'modalidade', 'retirada']

    def __init__(self, *args, material, **kwargs):
        super().__init__(*args, **kwargs)
        self.material = material
        unidade = material.unidade_nome
        self.fields['quantidade'].label = f'Quantidade (em {material.unidade_plural})'
        self.fields['quantidade'].help_text = 'Quanto você quer negociar.'
        self.fields['preco'].label = f'Preço de 1 {unidade} (R$)'
        self.fields['preco'].help_text = (
            f'É o valor de 1 {unidade}, não o valor total. O total é calculado sozinho. Em doação, deixe em branco.'
        )
        self.fields['preco'].widget.attrs['placeholder'] = 'Ex.: 0,45'
        self.fields['modalidade'].help_text = 'Venda tem preço. Doação não tem valor.'

    def clean_quantidade(self):
        qtd = self.cleaned_data['quantidade']
        if qtd <= 0:
            raise forms.ValidationError('Informe uma quantidade maior que zero.')
        # anúncio de entrega única: não dá para propor mais do que existe
        if self.material.frequencia == 'unica' and qtd > self.material.quantidade:
            raise forms.ValidationError(
                f'O anúncio tem só {valores.quantidade_com_unidade(self.material.quantidade, self.material.unidade)} '
                'disponíveis.'
            )
        return qtd

    def clean(self):
        dados = super().clean()
        if dados.get('modalidade') == 'doacao':
            dados['preco'] = None
        elif dados.get('modalidade') == 'venda' and not dados.get('preco'):
            self.add_error('preco', 'Informe o preço por unidade para uma venda.')
        elif dados.get('preco') is not None and dados['preco'] < 0:
            self.add_error('preco', 'O preço não pode ser negativo.')

        quantidade, preco = dados.get('quantidade'), dados.get('preco')
        if dados.get('modalidade') == 'venda' and quantidade and preco and quantidade * preco > LIMITE_TOTAL:
            self.add_error('preco', 'O total passa do limite de R$ 9.999.999.999,99. Reduza a quantidade ou o preço.')
        return dados


class PropostaForm(TermosForm):
    """Primeira proposta: termos + mensagem opcional."""

    mensagem = forms.CharField(
        label='Mensagem para a outra empresa (opcional)',
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={'rows': 3}),
    )


class MensagemForm(forms.Form):
    texto = forms.CharField(
        label='Mensagem', max_length=1000, widget=forms.Textarea(attrs={'rows': 3})
    )

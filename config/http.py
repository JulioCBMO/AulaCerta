def dados_do_post(request):
    """
    Os dados enviados, mas só quando o método é POST.

    Não use `request.POST or None`: um POST sem nenhum campo é um QueryDict vazio,
    que é "falso", e o formulário voltaria sem validar e sem mostrar erro algum.
    """
    return request.POST if request.method == "POST" else None

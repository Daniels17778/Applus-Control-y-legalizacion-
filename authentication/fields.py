from django.db import models


class EncryptedTextField(models.TextField):
    """Compatibilidad de esquema para migraciones históricas.

    No se utiliza en modelos activos. Se conserva para poder aplicar las
    migraciones anteriores a la eliminación de las credenciales externas.
    """

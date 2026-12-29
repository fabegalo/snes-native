#include "cover_index.hpp"

#include <QCryptographicHash>
#include <QFile>
#include <QHash>
#include <QFileInfo>
#include <utility>

namespace nl {
namespace {
QHash<QByteArray, QString> read_index() {
    QFile file(QStringLiteral(":/covers.tsv"));
    QHash<QByteArray, QString> index;
    if (!file.open(QIODevice::ReadOnly)) return index;
    while (!file.atEnd()) {
        const auto line = file.readLine().trimmed();
        if (line.size() > 41 && line.at(40) == '\t')
            index.insert(line.left(40), QString::fromUtf8(line.sliced(41)));
    }
    return index;
}
} // namespace

QString cover_key(const QString& path, const QString& sha256) {
    if (sha256.size() != 64 || !QFileInfo(path).isFile()) return {};
    QFile rom(path);
    if (!rom.open(QIODevice::ReadOnly)) return {};
    const auto size = rom.size();
    if (size < 32768 || size > 8 * 1024 * 1024 + 512) return {};
    if (size % 32768 == 512 && !rom.seek(512)) return {};
    // SHA-1 identifies the No-Intro record. Check the launcher's SHA-256 as well
    // so a replacement on disk cannot bind new artwork to an old entry.
    QCryptographicHash catalog(QCryptographicHash::Sha1), imported(QCryptographicHash::Sha256);
    QByteArray chunk(128 * 1024, Qt::Uninitialized);
    while (rom.pos() < size) {
        const auto count = qMin<qint64>(chunk.size(), size - rom.pos());
        if (rom.read(chunk.data(), count) != count) return {};
        const QByteArrayView bytes(chunk.constData(), count);
        catalog.addData(bytes);
        imported.addData(bytes);
    }
    if (imported.result().toHex() != sha256.toLatin1().toLower()) return {};
    static const auto index = read_index();
    return index.value(catalog.result().toHex());
}
} // namespace nl

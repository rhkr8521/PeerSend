package com.rhkr8521.p2ptransfer

import org.junit.Assert.assertEquals
import org.junit.Test

class FilesTest {
    @Test
    fun namesForTheSameFile() {
        assertEquals(listOf("사진.jpg", "사진 (1).jpg", "사진 (2).jpg"), otherNames("사진.jpg").take(3).toList())
        assertEquals(listOf("README", "README (1)"), otherNames("README").take(2).toList())
        assertEquals("a.tar (1).gz", otherNames("a.tar.gz").elementAt(1))
        assertEquals(21, otherNames("a").count())
    }
}
